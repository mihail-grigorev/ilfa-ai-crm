import hashlib
import io
import json
import logging
import os
import posixpath
import subprocess
import tempfile
import threading
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import settings
from app.db.clickhouse import get_ch_client
from app.db.postgres import SessionLocal, lock_visit_writes
from app.models import AiOffer, FinanceShadowResult, IngestJob, IngestLog, PatientFlag, PatientProfile
from app.services.call_script import build_call_script
from app.services.finance_shadow import calculate_balance, classify_comment, comment_digest
from app.services.llm_service import analyze_visit_with_llm, get_llm_status
from app.services.pii_guard import build_anonymized_prompt
from app.services.xls_parser import ParsedVisit, parse_clinic_excel_with_report

logger = logging.getLogger("ilfa.etl")
MAX_REMOTE_LLM_PER_BATCH = 60

# Archive security limits (zip-bomb & path traversal protection)
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 500 * 1024 * 1024  # 500 MB
MAX_ARCHIVE_FILES = 15000
MAX_COMPRESSION_RATIO = 100


def compute_rfm_segment(recency_days: int, frequency: int, monetary: float) -> str:
    if monetary >= 150000 and recency_days > 180:
        return "VIP (риск оттока)"
    if monetary >= 150000 and frequency >= 3:
        return "VIP (регулярные)"
    if monetary >= 150000:
        return "VIP (регулярные)"
    if frequency == 1 and recency_days > 90:
        return "Разовые (пропали)"
    if recency_days > 180:
        return "Риск оттока"
    if frequency >= 3 and recency_days <= 90:
        return "Лояльные"
    if recency_days <= 45:
        return "Новые"
    return "Требуют внимания"


def decode_zip_filename(info: zipfile.ZipInfo) -> str:
    """Properly decodes Cyrillic filenames in ZIP archives (UTF-8 / CP866 / CP1251)."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        raw = info.filename.encode("cp437")
    except UnicodeEncodeError:
        return info.filename
    for enc in ("utf-8", "cp866", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return info.filename


def _is_unsafe_archive_path(path_str: str) -> bool:
    norm = path_str.replace("\\", "/")
    if norm.startswith("/") or (len(norm) >= 2 and norm[1] == ":"):
        return True
    parts = [p for p in norm.split("/") if p]
    if ".." in parts:
        return True
    cleaned = posixpath.normpath(norm)
    return cleaned.startswith("..") or cleaned.startswith("/")


def detect_upload_kind(filename: str, raw_bytes: bytes) -> Optional[str]:
    """Detects 'xls', 'xlsx', 'zip', 'rar', '7z', 'html', or 'csv' primarily by magic bytes."""
    if raw_bytes.startswith(b"Rar!\x1a\x07"):
        return "rar"
    if raw_bytes.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if raw_bytes.startswith(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"):
        return "xls"
    if raw_bytes.startswith(b"PK\x03\x04") or raw_bytes.startswith(b"PK\x05\x06"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                names = set(zf.namelist())
                if "[Content_Types].xml" in names and any(n.startswith("xl/") for n in names):
                    return "xlsx"
                return "zip"
        except Exception:
            return None

    head_text = raw_bytes[:2048].lstrip().decode("utf-8", errors="ignore").lower()
    if "<html" in head_text or "<table" in head_text:
        return "xls"

    low = (filename or "").strip().lower()
    if low.endswith(".csv"):
        return "csv"
    if low.endswith(".xls"):
        return "xls"
    if low.endswith(".xlsx"):
        return "xlsx"
    return None


def _extract_with_cli_archive(kind: str, filename: str, raw_bytes: bytes) -> List[Tuple[str, bytes]]:
    """Extracts .rar or .7z archive via unar/7z with symlink, path-traversal, and size checks."""
    entries: List[Tuple[str, bytes]] = []
    ext = ".rar" if kind == "rar" else ".7z"
    with tempfile.TemporaryDirectory() as tmpdir:
        archive_path = os.path.join(tmpdir, f"input{ext}")
        extract_dir = os.path.join(tmpdir, "extracted")
        os.makedirs(extract_dir, exist_ok=True)
        with open(archive_path, "wb") as f:
            f.write(raw_bytes)

        extracted_ok = False
        last_err = ""
        for cmd in (
            ["unar", "-q", "-f", "-o", extract_dir, archive_path],
            ["7z", "x", "-y", f"-o{extract_dir}", archive_path],
        ):
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
                if proc.returncode == 0:
                    extracted_ok = True
                    break
                last_err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            except FileNotFoundError:
                continue
            except Exception as exc:
                last_err = str(exc)

        if not extracted_ok:
            raise ValueError(f"Не удалось распаковать архив {filename}: {last_err}")

        total_bytes = 0
        total_files = 0
        real_extract_dir = os.path.realpath(extract_dir)

        for root, dirs, files in os.walk(extract_dir, followlinks=False):
            # Reject symlinks
            for d in list(dirs):
                dpath = os.path.join(root, d)
                if os.path.islink(dpath):
                    dirs.remove(d)
            norm_root = root.replace("\\", "/")
            if "__MACOSX" in norm_root:
                continue
            for fname in files:
                if fname.startswith("._") or fname.startswith("~$"):
                    continue
                fpath = os.path.join(root, fname)
                if os.path.islink(fpath):
                    raise ValueError(f"Обнаружена запрещённая символическая ссылка в архиве: {fname}")
                if not os.path.realpath(fpath).startswith(real_extract_dir):
                    raise ValueError(f"Обнаружена попытка Path Traversal в архиве: {fname}")

                total_files += 1
                if total_files > MAX_ARCHIVE_FILES:
                    raise ValueError(f"Превышен лимит файлов в архиве ({MAX_ARCHIVE_FILES})")

                if fname.lower().endswith((".xls", ".xlsx", ".csv")):
                    fsize = os.path.getsize(fpath)
                    total_bytes += fsize
                    if total_bytes > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                        raise ValueError("Превышен лимит распакованного размера архива (zip-bomb защита)")
                    with open(fpath, "rb") as ef:
                        entries.append((fname, ef.read()))

    if not entries:
        raise ValueError(f"Внутри архива {filename} не найдено табличных файлов")
    return entries


def unpack_excel_entries(filename: str, raw_bytes: bytes) -> List[Tuple[str, bytes]]:
    """Returns list of (inner_filename, bytes) with zip-bomb, symlink, and path-traversal protection."""
    kind = detect_upload_kind(filename, raw_bytes)
    if kind in ("xls", "xlsx", "csv"):
        return [(os.path.basename(filename), raw_bytes)]

    if kind in ("rar", "7z"):
        return _extract_with_cli_archive(kind, filename, raw_bytes)

    if kind != "zip":
        raise ValueError("Поддерживаются только файлы .xls, .xlsx, .csv, .zip и .rar")

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError("Повреждённый .zip архив") from exc

    entries: List[Tuple[str, bytes]] = []
    total_uncompressed = 0
    total_files = 0

    for info in zf.infolist():
        if info.is_dir():
            continue
        # Reject symlinks (UNIX mode 0120000)
        if ((info.external_attr >> 16) & 0o170000) == 0o120000:
            raise ValueError(f"Обнаружена запрещённая символическая ссылка в ZIP: {info.filename}")

        decoded_name = decode_zip_filename(info).replace("\\", "/")
        if _is_unsafe_archive_path(decoded_name):
            raise ValueError(f"Обнаружена попытка Path Traversal в ZIP: {decoded_name}")

        total_files += 1
        if total_files > MAX_ARCHIVE_FILES:
            raise ValueError(f"Превышен лимит файлов в ZIP ({MAX_ARCHIVE_FILES})")

        if info.compress_size > 0 and (info.file_size / info.compress_size) > MAX_COMPRESSION_RATIO:
            raise ValueError(f"Подозрительный коэффициент сжатия (zip-bomb защита): {decoded_name}")

        total_uncompressed += info.file_size
        if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
            raise ValueError("Превышен лимит распакованного размера ZIP (zip-bomb защита)")

        if "__MACOSX/" in decoded_name or decoded_name.startswith("__MACOSX"):
            continue
        base_name = os.path.basename(decoded_name)
        if not base_name or base_name.startswith("._") or base_name.startswith("~$"):
            continue
        if base_name.lower().endswith((".xls", ".xlsx", ".csv")):
            data = zf.read(info.filename)
            if len(data) > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                raise ValueError("Файл превышает допустимый размер после распаковки")
            entries.append((base_name, data))

    if not entries:
        raise ValueError("Внутри .zip архива не найдено файлов .xls, .xlsx или .csv")
    return entries


def _update_job(db: Session, job: IngestJob, steps: List[str], **kwargs: Any):
    for k, v in kwargs.items():
        setattr(job, k, v)
    job.steps = json.dumps(steps[-80:], ensure_ascii=False)
    job.updated_at = datetime.utcnow()
    db.commit()


def _chunked(seq: List[Any], size: int):
    for i in range(0, len(seq), size):
        yield seq[i : i + size]


def _make_deterministic_item_id(
    visit_id: int,
    patient_id: str,
    idx: int,
    service_name: str,
    doctor_name: str,
    qty: float,
    line_sum: float,
) -> uuid.UUID:
    key = f"{visit_id}:{patient_id}:{idx}:{service_name}:{doctor_name}:{qty}:{round(line_sum, 2)}"
    return uuid.uuid5(uuid.NAMESPACE_DNS, key)


def process_ingest_job(
    job_id: uuid.UUID,
    filename: str,
    raw_bytes: bytes,
    uploaded_by_email: str,
):
    """
    Two-phase background worker:
      Phase 1: Unpack, SHA-256 deduplication, parse with quality report,
               write ClickHouse FIRST, then commit PostgreSQL IngestLog & profiles atomically.
      Phase 2: Parallel AI analysis on visits with non-empty comments.
    """
    db = SessionLocal()
    steps: List[str] = []
    try:
        job = db.query(IngestJob).filter(IngestJob.job_id == job_id).first()
        if not job:
            return

        _update_job(db, job, steps, status="parsing")

        entries = unpack_excel_entries(filename, raw_bytes)
        steps.append(f"1. Распаковано файлов: {len(entries)} (из {filename})")
        _update_job(db, job, steps, files_total=len(entries), files_unpacked=len(entries))

        entries_with_hash = [(fname, fbytes, hashlib.sha256(fbytes).hexdigest()) for fname, fbytes in entries]
        all_hashes = [h for _, _, h in entries_with_hash]
        lock_visit_writes(db)
        existing_hashes = set()
        for chunk in _chunked(all_hashes, 2000):
            existing_hashes.update(
                row[0] for row in db.query(IngestLog.sha256).filter(IngestLog.sha256.in_(chunk)).all()
            )

        unique_entries = []
        dup_count = 0
        seen_in_batch = set()
        for fname, fbytes, sha in entries_with_hash:
            if sha in existing_hashes or sha in seen_in_batch:
                dup_count += 1
            else:
                seen_in_batch.add(sha)
                unique_entries.append((fname, fbytes, sha))

        if dup_count > 0:
            steps.append(f"2. SHA-256 дедупликация: пропущено дубликатов — {dup_count}")

        parsed_visits: List[ParsedVisit] = []
        ingest_logs_to_insert: List[IngestLog] = []
        failed_count = 0
        parsed_files_count = 0
        total_valid_rows = 0
        total_missing_dates = 0
        total_empty_doctors = 0
        total_fractional_qty = 0
        now_dt = datetime.utcnow()

        for fname, fbytes, sha in unique_entries:
            try:
                qrep = parse_clinic_excel_with_report(fname, fbytes)
                visits = qrep.visits
                parsed_visits.extend(visits)
                parsed_files_count += 1
                total_valid_rows += qrep.valid_rows
                total_missing_dates += qrep.skipped_missing_date
                total_empty_doctors += qrep.empty_doctor_count
                total_fractional_qty += qrep.fractional_qty_count
                rows_cnt = sum(max(1, len(v.items)) for v in visits)
                ingest_logs_to_insert.append(
                    IngestLog(
                        filename=fname[:255],
                        sha256=sha,
                        rows_processed=rows_cnt,
                        status="Processed",
                        pipeline_steps=json.dumps(
                            [
                                f"Файл {fname}: визитов {len(visits)}, валидных строк {qrep.valid_rows}, "
                                f"пропущено без даты {qrep.skipped_missing_date}, пустых врачей {qrep.empty_doctor_count}"
                            ],
                            ensure_ascii=False,
                        ),
                        uploaded_by_email=uploaded_by_email,
                        created_at=now_dt,
                    )
                )
            except Exception as exc:
                failed_count += 1
                logger.warning("Failed parsing %s: %s", fname, exc)
                if failed_count <= 10:
                    steps.append(f"Ошибка парсинга {fname}: {exc}")

        steps.append(
            f"3. Парсинг завершён: файлов {parsed_files_count}, визитов {len(parsed_visits)}, "
            f"валидных строк {total_valid_rows}, пропущено без даты {total_missing_dates}, "
            f"пустых врачей {total_empty_doctors}, дробных кол-в {total_fractional_qty}, ошибок {failed_count}"
        )

        if not parsed_visits:
            _update_job(
                db,
                job,
                steps,
                status="completed",
                files_parsed=parsed_files_count,
                files_duplicate=dup_count,
                files_failed=failed_count,
                visits_saved=0,
            )
            return

        # Reference date for RFM Recency = MAX(visit_date) in loaded dataset
        max_visit_date = max(v.visit_date for v in parsed_visits)

        patient_ids = list({v.patient_id for v in parsed_visits})
        existing_profiles = {}
        for chunk in _chunked(patient_ids, 2000):
            for p in db.query(PatientProfile).filter(PatientProfile.patient_id.in_(chunk)).all():
                existing_profiles[p.patient_id] = p

        upsert_records: Dict[str, Dict[str, Any]] = {}
        patient_clinical: Dict[str, Dict[str, Any]] = {}

        for v in parsed_visits:
            pid = v.patient_id
            if pid not in upsert_records:
                existing = existing_profiles.get(pid)
                upsert_records[pid] = {
                    "patient_id": pid,
                    "last_name": v.last_name,
                    "first_name": v.first_name,
                    "middle_name": v.middle_name,
                    "phone": v.phone or (existing.phone if existing else None),
                    "gender": v.gender or (existing.gender if existing else None),
                    "ltv_total": float(existing.ltv_total or 0) if existing else 0.0,
                    "total_visits": int(existing.total_visits or 0) if existing else 0,
                    "first_visit_date": v.visit_date,
                    "last_visit_date": existing.last_visit_date if existing else v.visit_date,
                    "admin_notes": existing.admin_notes if existing else None,
                    "updated_at": now_dt,
                }
                patient_clinical[pid] = {
                    "has_implant": False,
                    "cats": set(),
                }

            rec = upsert_records[pid]
            rec["ltv_total"] = round(rec["ltv_total"] + v.total_sum, 2)
            rec["total_visits"] += 1
            if v.visit_date < rec["first_visit_date"]:
                rec["first_visit_date"] = v.visit_date
            if rec["last_visit_date"] is None or v.visit_date > rec["last_visit_date"]:
                rec["last_visit_date"] = v.visit_date
                if v.visit_date > max_visit_date:
                    max_visit_date = v.visit_date
            if v.gender and not rec["gender"]:
                rec["gender"] = v.gender
            if v.raw_comment:
                rec["admin_notes"] = v.raw_comment[:1000]

            clin = patient_clinical[pid]
            for it in v.items:
                clin["cats"].add(it.category)
                low_srv = it.service_name.lower()
                if any(k in low_srv for k in ("имплант", "straumann", "osstem", "синус", "костн")):
                    clin["has_implant"] = True
            if "имплант" in (v.raw_comment or "").lower():
                clin["has_implant"] = True

        for pid, rec in upsert_records.items():
            days_since = max(0, (max_visit_date - (rec["last_visit_date"] or max_visit_date)).days)
            rec["rfm_segment"] = compute_rfm_segment(days_since, rec["total_visits"], rec["ltv_total"])

        # Phase 1.4: Write ClickHouse FIRST before marking files as Processed in PostgreSQL
        ch = get_ch_client()
        rt_rows = []
        fact_rows = []
        doctors_rows = {}
        services_rows = {}

        for v in parsed_visits:
            rt_rows.append(
                [
                    v.visit_id,
                    v.patient_id,
                    v.visit_date,
                    v.author,
                    v.raw_comment or None,
                    v.is_empty_visit,
                    round(v.total_sum, 2),
                    "speed",
                    now_dt,
                ]
            )
            for idx, item in enumerate(v.items):
                doc_id = "DOC-" + hashlib.sha256(item.doctor_name.encode("utf-8")).hexdigest()[:16].upper()
                srv_id = "SRV-" + hashlib.sha256(item.service_name.encode("utf-8")).hexdigest()[:16].upper()
                doctors_rows[doc_id] = [doc_id, item.doctor_name, item.category]
                services_rows[srv_id] = [srv_id, item.service_name, item.item_type, item.category]
                det_item_id = _make_deterministic_item_id(
                    v.visit_id,
                    v.patient_id,
                    idx,
                    item.service_name,
                    item.doctor_name,
                    item.qty,
                    item.line_sum,
                )
                fact_rows.append(
                    [
                        det_item_id,
                        v.visit_id,
                        v.patient_id,
                        doc_id,
                        srv_id,
                        item.service_name,
                        item.category,
                        item.doctor_name,
                        v.visit_date,
                        float(item.qty),
                        round(item.price, 2),
                        round(item.line_sum, 2),
                    ]
                )

        if rt_rows:
            ch.insert(
                f"{settings.CLICKHOUSE_DB}.rt_visits",
                rt_rows,
                column_names=[
                    "visit_id", "patient_id", "visit_date", "author",
                    "raw_comment", "is_empty_visit", "total_sum", "source_layer", "updated_at",
                ],
            )
        if fact_rows:
            ch.insert(
                f"{settings.CLICKHOUSE_DB}.fact_visit_items",
                fact_rows,
                column_names=[
                    "item_id", "visit_id", "patient_id", "doctor_id", "service_id",
                    "service_name", "service_category", "doctor_name", "visit_date", "qty", "price", "line_sum",
                ],
            )
        if doctors_rows:
            ch.insert(
                f"{settings.CLICKHOUSE_DB}.dim_doctors",
                list(doctors_rows.values()),
                column_names=["doctor_id", "doctor_name_clean", "specialization"],
            )
        if services_rows:
            ch.insert(
                f"{settings.CLICKHOUSE_DB}.dim_services",
                list(services_rows.values()),
                column_names=["service_id", "service_name", "item_type", "category"],
            )

        dim_pat_rows = []
        rfm_rows = []
        for pid, rec in upsert_records.items():
            days_since = max(0, (max_visit_date - (rec["last_visit_date"] or max_visit_date)).days)
            dim_pat_rows.append(
                [
                    pid,
                    rec["gender"],
                    rec["first_visit_date"],
                    rec["last_visit_date"],
                    rec["total_visits"],
                    round(rec["ltv_total"], 2),
                    now_dt,
                ]
            )
            rfm_rows.append(
                [pid, days_since, rec["total_visits"], round(rec["ltv_total"], 2), rec["rfm_segment"], now_dt]
            )

        if dim_pat_rows:
            ch.insert(
                f"{settings.CLICKHOUSE_DB}.dim_patients",
                dim_pat_rows,
                column_names=[
                    "patient_id", "gender", "first_visit_date", "last_visit_date",
                    "total_visits", "ltv_total", "updated_at",
                ],
            )
        if rfm_rows:
            ch.insert(
                f"{settings.CLICKHOUSE_DB}.mart_patient_rfm",
                rfm_rows,
                column_names=[
                    "patient_id", "recency_days", "frequency_count",
                    "monetary_sum", "rfm_segment", "calculated_at",
                ],
            )

        # Phase 1.5: Only AFTER ClickHouse writes succeed, UPSERT PostgreSQL profiles and save IngestLog
        pg_values = [
            {k: v for k, v in rec.items() if k != "first_visit_date"}
            for rec in upsert_records.values()
        ]
        for chunk in _chunked(pg_values, 500):
            stmt = pg_insert(PatientProfile.__table__).values(chunk)
            stmt = stmt.on_conflict_do_update(
                index_elements=["patient_id"],
                set_={
                    "last_name": stmt.excluded.last_name,
                    "first_name": stmt.excluded.first_name,
                    "middle_name": stmt.excluded.middle_name,
                    "phone": stmt.excluded.phone,
                    "gender": stmt.excluded.gender,
                    "rfm_segment": stmt.excluded.rfm_segment,
                    "ltv_total": stmt.excluded.ltv_total,
                    "total_visits": stmt.excluded.total_visits,
                    "last_visit_date": stmt.excluded.last_visit_date,
                    "admin_notes": stmt.excluded.admin_notes,
                    "updated_at": stmt.excluded.updated_at,
                },
            )
            db.execute(stmt)

        for chunk in _chunked(ingest_logs_to_insert, 1000):
            db.bulk_save_objects(chunk)
        db.commit()

        # Phase 2: Background AI analysis ONLY for visits with non-empty doctor comment
        latest_comment_by_pid: Dict[str, ParsedVisit] = {}
        for v in parsed_visits:
            if not v.raw_comment or not v.raw_comment.strip():
                continue
            prev = latest_comment_by_pid.get(v.patient_id)
            if prev is None or (v.visit_date, v.visit_id) >= (prev.visit_date, prev.visit_id):
                latest_comment_by_pid[v.patient_id] = v

        visits_with_comments = list(latest_comment_by_pid.values())
        shadow_candidates: List[ParsedVisit] = []
        if settings.FINANCE_SHADOW_ENABLED:
            for v in visits_with_comments:
                digest = comment_digest(v.raw_comment)
                if not db.query(FinanceShadowResult.result_id).filter(
                    FinanceShadowResult.source_visit_id == v.visit_id,
                    FinanceShadowResult.patient_id == v.patient_id,
                    FinanceShadowResult.input_sha256 == digest,
                ).first():
                    shadow_candidates.append(v)
        llm_status = get_llm_status()
        allow_remote = llm_status["active_provider"] != "offline_rules"

        steps.append(
            f"4. Bulk-запись завершена: {len(rt_rows)} визитов, {len(fact_rows)} услуг, {len(upsert_records)} пациентов. "
            f"AI-анализ ({llm_status['label']}): {len(visits_with_comments)} уникальных пациентов с комментариями"
        )
        _update_job(
            db,
            job,
            steps,
            status="ai_processing" if visits_with_comments else "completed",
            files_parsed=parsed_files_count,
            files_duplicate=dup_count,
            files_failed=failed_count,
            visits_saved=len(rt_rows),
            ai_total=len(visits_with_comments),
            ai_completed=0,
        )

        if not visits_with_comments:
            return

        def _priority_score(v: ParsedVisit) -> Tuple[int, float]:
            txt = v.raw_comment.lower()
            kw_hit = int(
                any(
                    k in txt
                    for k in ("ждем", "ждём", "коронк", "имплант", "беспокоить", "остаток", "гигиен", "элайнер", "перенос")
                )
            )
            return (kw_hit, float(upsert_records[v.patient_id]["ltv_total"]))

        visits_with_comments.sort(key=_priority_score, reverse=True)

        sem = threading.Semaphore(max(1, settings.LLM_MAX_CONCURRENCY))
        remote_counter = {"count": 0}
        counter_lock = threading.Lock()

        def analyze_one(v: ParsedVisit) -> Tuple[ParsedVisit, str, Dict[str, Any]]:
            rec = upsert_records[v.patient_id]
            clin = patient_clinical[v.patient_id]
            cats = clin["cats"]
            hygiene_only = bool(cats) and cats.issubset({"Профгигиена", "Диагностика и осмотр"})
            days_since = max(0, (max_visit_date - (rec["last_visit_date"] or max_visit_date)).days)
            services_summary = ", ".join(i.service_name for i in v.items)
            anon_prompt = build_anonymized_prompt(
                patient_id=v.patient_id,
                gender=rec.get("gender"),
                rfm_segment=rec["rfm_segment"],
                ltv_total=float(rec["ltv_total"]),
                days_since_last_visit=days_since,
                raw_comment=v.raw_comment,
                services_summary=services_summary,
                known_name_parts=[v.last_name, v.first_name, v.middle_name or ""],
                known_phone=rec.get("phone"),
            )
            use_remote = False
            if allow_remote:
                with counter_lock:
                    if remote_counter["count"] < MAX_REMOTE_LLM_PER_BATCH:
                        remote_counter["count"] += 1
                        use_remote = True

            with sem:
                ai_res = analyze_visit_with_llm(
                    anonymized_prompt=anon_prompt,
                    raw_comment=v.raw_comment,
                    ltv_total=float(rec["ltv_total"]),
                    days_since_last_visit=days_since,
                    has_implant=clin["has_implant"],
                    hygiene_only=hygiene_only,
                    total_visits=int(rec["total_visits"]),
                    allow_remote_llm=use_remote,
                )
            if settings.FINANCE_CLASSIFIER_ENABLED:
                # Explicit replacement: do not fall back to legacy extraction.
                try:
                    balance, _, requires_review = calculate_balance(v.raw_comment)
                    ai_res["financial_balance"] = balance
                    if requires_review:
                        ai_res["inferred_context"] = (
                            str(ai_res.get("inferred_context") or "")[:420]
                            + " | Финансовая классификация требует проверки"
                        )
                except Exception:
                    ai_res["financial_balance"] = 0.0
                    ai_res["inferred_context"] = (
                        str(ai_res.get("inferred_context") or "")[:420]
                        + " | Финансовая классификация недоступна: требуется проверка"
                    )
            return v, anon_prompt, ai_res

        created_offers = 0
        dnd_blocked = 0
        ai_done = 0
        flags_batch: List[PatientFlag] = []
        offers_batch: List[AiOffer] = []
        today = date.today()

        existing_draft_pids = {
            row[0]
            for row in db.query(AiOffer.patient_id).filter(AiOffer.status == "Draft").all()
        }

        with ThreadPoolExecutor(max_workers=max(1, settings.LLM_MAX_CONCURRENCY)) as pool:
            futures = [pool.submit(analyze_one, v) for v in visits_with_comments]
            for fut in as_completed(futures):
                v, anon_prompt, ai_res = fut.result()
                ai_done += 1

                dnd_date: Optional[date] = None
                if ai_res.get("do_not_disturb_until"):
                    try:
                        dnd_date = datetime.strptime(str(ai_res["do_not_disturb_until"])[:10], "%Y-%m-%d").date()
                    except ValueError:
                        dnd_date = None

                unfinished = bool(ai_res.get("unfinished_treatment", False))
                flag = PatientFlag(
                    patient_id=v.patient_id,
                    source_visit_id=v.visit_id,
                    do_not_disturb_until=dnd_date,
                    needs_hygiene=bool(ai_res.get("needs_hygiene", False)),
                    unfinished_treatment=unfinished,
                    financial_balance=float(ai_res.get("financial_balance") or 0),
                    inferred_context=str(ai_res.get("inferred_context") or "")[:500],
                    extracted_at=datetime.utcnow(),
                )
                flags_batch.append(flag)

                if dnd_date and dnd_date >= today:
                    dnd_blocked += 1
                    if dnd_blocked <= 15:
                        steps.append(f"  DND-защита ({v.patient_id}): до {dnd_date.strftime('%d.%m.%Y')} [{ai_res['llm_provider']}]")
                elif ai_res.get("should_create_offer") and ai_res.get("offer_text") and v.patient_id not in existing_draft_pids:
                    existing_draft_pids.add(v.patient_id)
                    rec = upsert_records[v.patient_id]
                    offers_batch.append(
                        AiOffer(
                            patient_id=v.patient_id,
                            source_visit_id=v.visit_id,
                            llm_provider=ai_res["llm_provider"],
                            anonymized_prompt=anon_prompt,
                            offer_text=ai_res["offer_text"],
                            call_script=build_call_script(
                                ai_res,
                                first_name=v.first_name,
                                visit_date=v.visit_date,
                                services=((item.service_name, item.category) for item in v.items),
                            ),
                            channel="call_center" if ai_res.get("recommended_action") == "call" else "whatsapp_xlsx",
                            recommended_action=ai_res.get("recommended_action") or ("call" if (float(rec["ltv_total"]) >= 150000 or unfinished) else "message"),
                            priority=ai_res.get("priority") or ("high" if (float(rec["ltv_total"]) >= 150000 or unfinished) else "normal"),
                            ai_rationale=ai_res.get("ai_rationale") or ai_res.get("inferred_context"),
                            status="Draft",
                            trigger_reason=ai_res.get("trigger_reason") or ai_res.get("inferred_context"),
                            estimated_revenue=float(ai_res.get("estimated_revenue") or 0),
                            created_at=datetime.utcnow(),
                        )
                    )
                    created_offers += 1
                    if created_offers <= 15:
                        steps.append(f"  Draft-оффер ({v.patient_id}): {ai_res['trigger_reason']} [{ai_res['llm_provider']}]")

                if ai_done % 25 == 0 or ai_done == len(visits_with_comments):
                    _update_job(
                        db,
                        job,
                        steps,
                        ai_completed=ai_done,
                        created_offers=created_offers,
                        dnd_blocked=dnd_blocked,
                    )

        for chunk in _chunked(flags_batch, 1000):
            db.bulk_save_objects(chunk)
        for chunk in _chunked(offers_batch, 1000):
            db.bulk_save_objects(chunk)

        # Isolated transaction: shadow persistence cannot roll back legacy data.
        for v in shadow_candidates:
            shadow_db = SessionLocal()
            try:
                events = classify_comment(v.raw_comment)
                shadow_db.add(FinanceShadowResult(
                    source_visit_id=v.visit_id, patient_id=v.patient_id,
                    input_sha256=comment_digest(v.raw_comment), classifier_version=settings.FINANCE_CLASSIFIER_VERSION,
                    outcome="processed", event_count=len(events), events_json=json.dumps(events, ensure_ascii=False),
                    processed_at=datetime.utcnow(),
                ))
                shadow_db.commit()
            except Exception:
                shadow_db.rollback()
                logger.warning("Finance shadow processing failed; legacy ingest remains unchanged")
            finally:
                shadow_db.close()

        steps.append(
            f"5. Завершено: AI-флагов {len(flags_batch)}, черновиков офферов {created_offers}, DND {dnd_blocked}; shadow {len(shadow_candidates)}"
        )
        _update_job(
            db,
            job,
            steps,
            status="completed",
            ai_completed=ai_done,
            created_offers=created_offers,
            dnd_blocked=dnd_blocked,
        )
    except Exception as exc:
        logger.exception("Ingest job %s failed", job_id)
        db.rollback()
        try:
            job = db.query(IngestJob).filter(IngestJob.job_id == job_id).first()
            if job:
                steps.append(f"Критическая ошибка: {exc}")
                _update_job(db, job, steps, status="failed", error_message=str(exc))
        except Exception:
            pass
    finally:
        db.close()


def run_batch_recalculate(
    db: Session,
    aggregate: Optional[Callable] = None,
) -> Dict[str, Any]:
    """Merge visits and refresh RFM/LTV from a consistent snapshot."""
    lock_visit_writes(db)
    ch = get_ch_client()
    now_dt = datetime.utcnow()

    visits_res = ch.query(
        f"""
        SELECT
            visit_id,
            patient_id,
            visit_date,
            author,
            raw_comment,
            is_empty_visit,
            total_sum
        FROM {settings.CLICKHOUSE_DB}.v_all_visits
        """
    )
    visits = visits_res.result_rows
    batch_rows = []
    patient_agg: Dict[str, Dict[str, Any]] = {}
    global_max_date: Optional[date] = None

    for row in visits:
        vid, pid, vdate, author, comment, is_empty, total_sum = row
        total_f = float(total_sum or 0)
        batch_rows.append([vid, pid, vdate, author, comment, is_empty, round(total_f, 2), "batch", now_dt])

        if aggregate is not None:
            continue
        if global_max_date is None or vdate > global_max_date:
            global_max_date = vdate

        if pid not in patient_agg:
            patient_agg[pid] = {
                "first_date": vdate,
                "last_date": vdate,
                "visits": 0,
                "ltv": 0.0,
            }
        agg = patient_agg[pid]
        agg["visits"] += 1
        agg["ltv"] += total_f
        if vdate < agg["first_date"]:
            agg["first_date"] = vdate
        if vdate > agg["last_date"]:
            agg["last_date"] = vdate

    if aggregate is not None and visits:
        global_max_date, patient_agg = aggregate(visits)

    if batch_rows:
        ch.insert(
            f"{settings.CLICKHOUSE_DB}.batch_visits",
            batch_rows,
            column_names=[
                "visit_id", "patient_id", "visit_date", "author",
                "raw_comment", "is_empty_visit", "total_sum", "source_layer", "updated_at",
            ],
        )

    dim_pat_rows = []
    rfm_rows = []
    updated_pg = 0
    ref_date = global_max_date or date.today()
    profiles_by_id = {p.patient_id: p for p in db.query(PatientProfile).all()}

    for pid, agg in patient_agg.items():
        recency = max(0, (ref_date - agg["last_date"]).days)
        seg = compute_rfm_segment(recency, agg["visits"], agg["ltv"])
        profile = profiles_by_id.get(pid)
        gender = profile.gender if profile else None

        dim_pat_rows.append(
            [pid, gender, agg["first_date"], agg["last_date"], agg["visits"], round(agg["ltv"], 2), now_dt]
        )
        rfm_rows.append([pid, recency, agg["visits"], round(agg["ltv"], 2), seg, now_dt])

        if profile:
            profile.ltv_total = round(agg["ltv"], 2)
            profile.total_visits = agg["visits"]
            profile.last_visit_date = agg["last_date"]
            profile.rfm_segment = seg
            profile.updated_at = now_dt
            updated_pg += 1

    if dim_pat_rows:
        ch.insert(
            f"{settings.CLICKHOUSE_DB}.dim_patients",
            dim_pat_rows,
            column_names=[
                "patient_id", "gender", "first_visit_date", "last_visit_date",
                "total_visits", "ltv_total", "updated_at",
            ],
        )
    if rfm_rows:
        ch.insert(
            f"{settings.CLICKHOUSE_DB}.mart_patient_rfm",
            rfm_rows,
            column_names=[
                "patient_id", "recency_days", "frequency_count",
                "monetary_sum", "rfm_segment", "calculated_at",
            ],
        )

    db.commit()
    return {
        "status": "Completed",
        "patients_updated": updated_pg,
        "visits_merged": len(batch_rows),
        "message": f"Batch-пересчёт завершён: объединено {len(batch_rows)} визитов, обновлено {updated_pg} профилей RFM/LTV",
    }


def sanitize_excel_cell(val: Any) -> Any:
    """Protects XLSX exports from Formula Injection (CWE-1236)."""
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{val}"
    return val


def build_excel_bytes(title: str, headers: List[str], rows: List[List[Any]]) -> bytes:
    return build_multi_sheet_excel([(title, headers, rows)])


def build_multi_sheet_excel(sheets: List[Tuple[str, List[str], List[List[Any]]]]) -> bytes:
    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="10B981", end_color="10B981", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    for idx, (title, headers, rows) in enumerate(sheets):
        ws = wb.active if idx == 0 else wb.create_sheet()
        ws.title = title[:31]
        ws.append([sanitize_excel_cell(h) for h in headers])
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for r in rows:
            ws.append([sanitize_excel_cell(c) for c in r])
        for col in ws.columns:
            max_len = max((len(str(cell.value or "")) for cell in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 55)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
