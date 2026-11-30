import io
import json
import logging
import zipfile
from typing import List
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
import xlwt

from app.config import settings
from app.db.postgres import get_db
from app.models import IngestJob, IngestLog, User
from app.schemas import BatchRecalculateResponse, IngestJobOut, IngestLogOut
from app.services.auth import require_roles
from app.services.etl import detect_upload_kind, process_ingest_job, run_batch_recalculate

logger = logging.getLogger("ilfa.ingest")
router = APIRouter(prefix="/ingest", tags=["Ingestion"])


def _job_to_out(job: IngestJob) -> IngestJobOut:
    try:
        steps = json.loads(job.steps or "[]")
    except Exception:
        steps = []
    return IngestJobOut(
        job_id=job.job_id,
        filename=job.filename,
        status=job.status,
        files_total=job.files_total,
        files_unpacked=job.files_unpacked,
        files_parsed=job.files_parsed,
        files_duplicate=job.files_duplicate,
        files_failed=job.files_failed,
        visits_saved=job.visits_saved,
        ai_total=job.ai_total,
        ai_completed=job.ai_completed,
        created_offers=job.created_offers,
        dnd_blocked=job.dnd_blocked,
        steps=steps,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


async def _enqueue_upload(
    file: UploadFile,
    background_tasks: BackgroundTasks,
    db: Session,
    current_user: User,
) -> IngestJobOut:
    filename = (file.filename or "upload.xls").strip().strip('"').strip("'")
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Загружен пустой файл")

    detected_kind = detect_upload_kind(filename, raw_bytes)
    if detected_kind is None:
        logger.warning(
            "Rejected upload: filename=%r content_type=%r size=%d head=%r",
            file.filename,
            file.content_type,
            len(raw_bytes),
            raw_bytes[:8],
        )
        raise HTTPException(
            status_code=400,
            detail=f"Неподдерживаемый файл «{filename}». Разрешены только .xls, .xlsx, .zip и .rar",
        )

    # Normalize extension if filename was mangled but magic bytes identified archive/excel
    if not filename.lower().endswith((".xls", ".xlsx", ".zip", ".rar", ".7z")):
        filename = f"{filename}.{detected_kind}"

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Размер файла превышает лимит {settings.MAX_UPLOAD_MB} MB",
        )

    job = IngestJob(
        filename=filename[:255],
        status="queued",
        steps=json.dumps([f"Задача создана для {filename} ({len(raw_bytes) // 1024} KB)"], ensure_ascii=False),
        uploaded_by_email=current_user.email,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(
        process_ingest_job,
        job.job_id,
        filename,
        raw_bytes,
        current_user.email,
    )
    return _job_to_out(job)


@router.post("", response_model=IngestJobOut, status_code=status.HTTP_202_ACCEPTED)
async def ingest_direct(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "director"])),
):
    return await _enqueue_upload(file, background_tasks, db, current_user)


@router.post("/upload", response_model=IngestJobOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "director"])),
):
    return await _enqueue_upload(file, background_tasks, db, current_user)


@router.get("/status/{job_id}", response_model=IngestJobOut)
def get_ingest_status(
    job_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "director"])),
):
    job = db.query(IngestJob).filter(IngestJob.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Задача загрузки не найдена")
    return _job_to_out(job)


@router.get("/logs", response_model=List[IngestLogOut])
def get_ingest_logs(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "director"])),
):
    logs = db.query(IngestLog).order_by(IngestLog.created_at.desc()).limit(50).all()
    out = []
    for item in logs:
        try:
            steps = json.loads(item.pipeline_steps)
        except Exception:
            steps = [item.pipeline_steps]
        out.append(
            IngestLogOut(
                ingest_id=item.ingest_id,
                filename=item.filename,
                sha256=item.sha256,
                rows_processed=item.rows_processed,
                status=item.status,
                pipeline_steps=steps,
                uploaded_by_email=item.uploaded_by_email,
                created_at=item.created_at,
            )
        )
    return out


@router.post("/batch-recalculate", response_model=BatchRecalculateResponse)
def trigger_batch_recalculate(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "director"])),
):
    res = run_batch_recalculate(db)
    return BatchRecalculateResponse(**res)


def _build_demo_xls(
    visit_no: str,
    visit_date: str,
    patient: str,
    comment: str,
    service: str,
    doctor: str,
    price: float,
) -> bytes:
    wb = xlwt.Workbook(encoding="utf-8")
    ws = wb.add_sheet("Лист1")
    ws.write(0, 0, "Визит №")
    ws.write(0, 1, visit_no)
    ws.write(1, 0, "Дата")
    ws.write(1, 1, visit_date)
    ws.write(2, 0, "Пациент")
    ws.write(2, 1, patient)
    ws.write(3, 0, "Комментарий")
    ws.write(3, 1, comment)
    ws.write(5, 0, "Услуга / Товар")
    ws.write(5, 1, "Врач")
    ws.write(5, 2, "Кол-во")
    ws.write(5, 3, "Цена")
    ws.write(5, 4, "Сумма")
    ws.write(6, 0, service)
    ws.write(6, 1, doctor)
    ws.write(6, 2, 1)
    ws.write(6, 3, price)
    ws.write(6, 4, price)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.post("/demo", response_model=IngestJobOut, status_code=status.HTTP_202_ACCEPTED)
def ingest_demo_pack(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "director"])),
):
    demo_visits = [
        ("800101", "15.01.2025", "Соколова Елена Викторовна", "Ждем работу по коронке на импланте, остаток 2750 руб", "Установка циркониевой коронки на имплантат", "Иванов А.А.", 42000.0),
        ("800102", "18.02.2025", "Соколова Елена Викторовна", "Проведено сканирование, VIP пациент", "Интраоральное 3D-сканирование", "Иванов А.А.", 125000.0),
        ("800103", "10.03.2025", "Морозов Алексей Дмитриевич", "Рекомендована плановая профгигиена через 6 мес", "Профессиональная гигиена полости рта AirFlow", "Петрова Е.В.", 6500.0),
        ("800104", "05.11.2024", "Волкова Анна Сергеевна", "Установлен имплантат Straumann, контроль через год", "Имплантация Straumann BLT", "Смирнов И.О.", 95000.0),
        ("800105", "22.01.2025", "Кузнецов Павел Игоревич", "Первичный осмотр и чистка", "Профессиональная гигиена полости рта", "Петрова Е.В.", 5800.0),
        ("800106", "12.04.2025", "Новикова Ольга Андреевна", "Не беспокоить до июня, в командировке", "Лечение кариеса 26 зуба", "Орлова М.Н.", 11200.0),
    ]
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as zf:
        for idx, row in enumerate(demo_visits, start=1):
            zf.writestr(f"demo_visit_{idx}.xls", _build_demo_xls(*row))
    raw_bytes = zbuf.getvalue()
    filename = "ilfa_demo_pack.zip"

    job = IngestJob(
        filename=filename,
        status="queued",
        steps=json.dumps([f"Демо-пакет из {len(demo_visits)} визитов поставлен в очередь"], ensure_ascii=False),
        uploaded_by_email=current_user.email,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(
        process_ingest_job,
        job.job_id,
        filename,
        raw_bytes,
        current_user.email,
    )
    return _job_to_out(job)
