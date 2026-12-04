from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.db.clickhouse import get_ch_client, get_visit_services
from app.db.postgres import get_db, lock_visit_writes
from app.models import AiOffer, CallTask, OfferPublication, PatientFlag, PatientProfile, User, VerificationCode
from app.schemas import (
    CallTaskOut,
    OfferOut,
    PatientCreateRequest,
    PatientDetailOut,
    PatientFlagOut,
    PatientPageOut,
    PatientSummaryOut,
    PatientUpdateRequest,
    RequestDeleteResponse,
    VisitItemOut,
    VisitOut,
)
from app.services.auth import (
    generate_6digit_code,
    get_current_user,
    hash_verification_code,
    require_roles,
    verify_code_hash,
)
from app.services.call_script import build_call_script
from app.services.llm_service import analyze_visit_with_llm
from app.services.pii_guard import build_anonymized_prompt, pseudonymize_patient_id
from app.services.smtp_service import send_delete_patient_code_email

router = APIRouter(prefix="/patients", tags=["Patients"])

DELETE_CODE_TTL_MINUTES = 5
MAX_DELETE_ATTEMPTS = 5


def _build_patient_summary(profile: PatientProfile) -> PatientSummaryOut:
    today = date.today()
    flags = sorted(profile.flags, key=lambda f: f.extracted_at, reverse=True)
    offers = sorted(profile.offers, key=lambda o: o.created_at, reverse=True)
    latest_flag = flags[0] if flags else None
    latest_offer = offers[0] if offers else None
    dnd_until = latest_flag.do_not_disturb_until if latest_flag else None
    is_dnd_active = bool(dnd_until and dnd_until >= today)
    needs_hygiene = any(f.needs_hygiene for f in flags[:2])
    unfinished = any(f.unfinished_treatment for f in flags[:2])
    balance = float(latest_flag.financial_balance) if latest_flag else 0.0
    ltv = float(profile.ltv_total or 0)
    full_name = " ".join(filter(None, [profile.last_name, profile.first_name, profile.middle_name]))

    if latest_offer:
        rec_action = latest_offer.recommended_action or ("call" if latest_offer.channel == "call_center" else "message")
        prio = latest_offer.priority or "medium"
        rationale = latest_offer.ai_rationale or latest_offer.trigger_reason
    elif is_dnd_active:
        rec_action = "message"
        prio = "normal"
        rationale = f"DND до {dnd_until.strftime('%d.%m.%Y')}" if dnd_until else "Не беспокоить"
    elif unfinished or ltv >= 150000:
        rec_action = "call"
        prio = "high"
        rationale = "Позвонить: незавершённое лечение" if unfinished else "Позвонить: VIP-пациент (высокий LTV)"
    elif needs_hygiene:
        rec_action = "message"
        prio = "normal"
        rationale = "Написать: плановая профгигиена и контрольный осмотр"
    else:
        rec_action = None
        prio = None
        rationale = latest_flag.inferred_context if latest_flag else profile.admin_notes

    return PatientSummaryOut(
        patient_id=profile.patient_id,
        full_name=full_name,
        phone=profile.phone,
        gender=profile.gender,
        rfm_segment=profile.rfm_segment,
        ltv_total=ltv,
        total_visits=int(profile.total_visits or 0),
        last_visit_date=profile.last_visit_date,
        do_not_disturb_until=dnd_until,
        is_dnd_active=is_dnd_active,
        needs_hygiene=needs_hygiene,
        unfinished_treatment=unfinished,
        financial_balance=balance,
        latest_context=latest_flag.inferred_context if latest_flag else profile.admin_notes,
        recommended_action=rec_action,
        priority=prio,
        ai_rationale=rationale,
    )


class PatientFilters:
    def __init__(
        self,
        search: Optional[str] = Query(default=None),
        rfm_segment: Optional[str] = Query(default=None),
        dnd_only: Optional[bool] = Query(default=None),
        unfinished_only: Optional[bool] = Query(default=None),
    ):
        self.search = search
        self.rfm_segment = rfm_segment
        self.dnd_only = dnd_only
        self.unfinished_only = unfinished_only


def _find_patients(
    db: Session,
    filters: PatientFilters,
    limit: int,
    offset: int = 0,
    by_name: bool = False,
) -> PatientPageOut:
    query = db.query(PatientProfile)
    if filters.rfm_segment and filters.rfm_segment != "ALL":
        query = query.filter(PatientProfile.rfm_segment == filters.rfm_segment)
    if filters.search and filters.search.strip():
        like = f"%{filters.search.strip()}%"
        query = query.filter(or_(
            PatientProfile.last_name.ilike(like),
            PatientProfile.first_name.ilike(like),
            PatientProfile.middle_name.ilike(like),
            PatientProfile.phone.ilike(like),
            PatientProfile.patient_id.ilike(like),
        ))

    if by_name:
        query = query.order_by(
            PatientProfile.last_name,
            PatientProfile.first_name,
            PatientProfile.middle_name,
            PatientProfile.patient_id,
        )
    else:
        query = query.order_by(PatientProfile.ltv_total.desc(), PatientProfile.patient_id)

    query = query.options(selectinload(PatientProfile.flags), selectinload(PatientProfile.offers))
    if not filters.dnd_only and not filters.unfinished_only:
        total = query.order_by(None).count()
        profiles = query.offset(offset).limit(limit).all()
        return PatientPageOut(items=[_build_patient_summary(profile) for profile in profiles], total=total)

    items = [_build_patient_summary(profile) for profile in query.all()]
    if filters.dnd_only:
        items = [item for item in items if item.is_dnd_active]
    if filters.unfinished_only:
        items = [item for item in items if item.unfinished_treatment]
    return PatientPageOut(items=items[offset:offset + limit], total=len(items))


@router.get("", response_model=List[PatientSummaryOut])
def list_patients(
    filters: PatientFilters = Depends(),
    limit: int = Query(default=250, ge=1, le=2000),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return _find_patients(db, filters, limit).items


@router.get("/page", response_model=PatientPageOut)
def list_patient_page(
    filters: PatientFilters = Depends(),
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return _find_patients(db, filters, limit, offset=offset, by_name=True)

def _split_fio(full_name: str):
    parts = [p for p in full_name.strip().split() if p]
    last_name = parts[0] if len(parts) >= 1 else "Пациент"
    first_name = parts[1] if len(parts) >= 2 else ""
    middle_name = " ".join(parts[2:]) if len(parts) >= 3 else None
    return last_name, first_name, middle_name


@router.post("", response_model=PatientSummaryOut, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "director"])),
):
    norm = " ".join(payload.full_name.lower().strip().split())
    pid = pseudonymize_patient_id(norm)
    if db.query(PatientProfile).filter(PatientProfile.patient_id == pid).first():
        pid = pseudonymize_patient_id(f"{norm}:{datetime.utcnow().isoformat()}")

    last_name, first_name, middle_name = _split_fio(payload.full_name)
    profile = PatientProfile(
        patient_id=pid,
        last_name=last_name,
        first_name=first_name,
        middle_name=middle_name,
        phone=payload.phone.strip() if payload.phone else None,
        gender=payload.gender,
        rfm_segment=payload.rfm_segment,
        ltv_total=payload.ltv_total,
        total_visits=0,
        admin_notes=payload.admin_notes,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return _build_patient_summary(profile)


@router.patch("/{patient_id}", response_model=PatientSummaryOut)
def update_patient(
    patient_id: str,
    payload: PatientUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["admin", "director"])),
):
    profile = db.query(PatientProfile).filter(PatientProfile.patient_id == patient_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Пациент не найден")

    if payload.full_name is not None:
        last_name, first_name, middle_name = _split_fio(payload.full_name)
        profile.last_name = last_name
        profile.first_name = first_name
        profile.middle_name = middle_name
    if payload.phone is not None:
        profile.phone = payload.phone.strip() or None
    if payload.gender is not None:
        profile.gender = payload.gender
    if payload.rfm_segment is not None:
        profile.rfm_segment = payload.rfm_segment
    if payload.ltv_total is not None:
        profile.ltv_total = payload.ltv_total
    if payload.admin_notes is not None:
        profile.admin_notes = payload.admin_notes

    db.commit()
    db.refresh(profile)
    return _build_patient_summary(profile)


@router.post("/{patient_id}/request-delete", response_model=RequestDeleteResponse)
async def request_delete_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin"])),
):
    profile = db.query(PatientProfile).filter(PatientProfile.patient_id == patient_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Пациент не найден")

    full_name = " ".join(filter(None, [profile.last_name, profile.first_name, profile.middle_name]))
    now = datetime.utcnow()

    db.query(VerificationCode).filter(
        VerificationCode.user_id == current_user.id,
        VerificationCode.purpose == "delete_patient",
        VerificationCode.target_id == patient_id,
        VerificationCode.used.is_(False),
    ).update({"used": True})

    code = generate_6digit_code()
    identifier = f"{current_user.id}:{patient_id}"
    vcode = VerificationCode(
        email=current_user.email,
        user_id=current_user.id,
        purpose="delete_patient",
        target_id=patient_id,
        code_hash=hash_verification_code(code, "delete_patient", identifier),
        expires_at=now + timedelta(minutes=DELETE_CODE_TTL_MINUTES),
        created_at=now,
    )
    db.add(vcode)
    db.commit()

    await send_delete_patient_code_email(
        to_email=current_user.email,
        admin_name=current_user.full_name,
        patient_id=patient_id,
        patient_name=full_name,
        code=code,
    )

    return RequestDeleteResponse(
        status="code_sent",
        email=current_user.email,
        expires_in_seconds=DELETE_CODE_TTL_MINUTES * 60,
    )


@router.delete("/{patient_id}")
def delete_patient(
    patient_id: str,
    confirmation_code: str = Query(..., min_length=6, max_length=6),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin"])),
):
    profile = db.query(PatientProfile).filter(PatientProfile.patient_id == patient_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Пациент не найден")

    now = datetime.utcnow()
    vcode = (
        db.query(VerificationCode)
        .filter(
            VerificationCode.user_id == current_user.id,
            VerificationCode.purpose == "delete_patient",
            VerificationCode.target_id == patient_id,
            VerificationCode.used.is_(False),
        )
        .order_by(VerificationCode.created_at.desc())
        .first()
    )
    if not vcode:
        raise HTTPException(status_code=400, detail="Сначала запросите 2FA-код подтверждения удаления")
    if vcode.expires_at < now:
        raise HTTPException(status_code=400, detail="Срок действия кода истёк. Запросите код заново.")
    if vcode.attempts >= MAX_DELETE_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Превышено количество попыток ввода кода")

    identifier = f"{current_user.id}:{patient_id}"
    if not verify_code_hash(confirmation_code, "delete_patient", identifier, vcode.code_hash):
        vcode.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Неверный код подтверждения")

    vcode.used = True

    lock_visit_writes(db)
    # Synchronous deletion from ClickHouse DWH
    ch = get_ch_client()
    for table in ("rt_visits", "batch_visits", "fact_visit_items", "dim_patients", "mart_patient_rfm"):
        ch.command(
            f"ALTER TABLE {settings.CLICKHOUSE_DB}.{table} DELETE WHERE patient_id = %(pid)s SETTINGS mutations_sync = 1",
            parameters={"pid": patient_id},
        )

    # Synchronous deletion from PostgreSQL
    db.query(CallTask).filter(CallTask.patient_id == patient_id).delete()
    db.query(AiOffer).filter(AiOffer.patient_id == patient_id).delete()
    db.query(PatientFlag).filter(PatientFlag.patient_id == patient_id).delete()
    db.delete(profile)
    db.commit()
    return {"status": "deleted", "patient_id": patient_id}


@router.get("/{patient_id}", response_model=PatientDetailOut)
def get_patient_detail(
    patient_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    profile = db.query(PatientProfile).filter(PatientProfile.patient_id == patient_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Пациент не найден")

    summary = _build_patient_summary(profile)

    ch = get_ch_client()
    visits_res = ch.query(
        f"""
        SELECT visit_id, visit_date, author, raw_comment, total_sum, source_layer
        FROM {settings.CLICKHOUSE_DB}.v_all_visits
        WHERE patient_id = %(pid)s
        ORDER BY visit_date DESC, visit_id DESC
        """,
        parameters={"pid": patient_id},
    )
    items_res = ch.query(
        f"""
        SELECT visit_id, service_name, doctor_name, qty, price, line_sum
        FROM {settings.CLICKHOUSE_DB}.fact_visit_items
        WHERE patient_id = %(pid)s
        """,
        parameters={"pid": patient_id},
    )

    items_by_visit = {}
    for row in items_res.result_rows:
        vid, sname, dname, qty, price, lsum = row
        items_by_visit.setdefault(int(vid), []).append(
            VisitItemOut(
                service_name=sname,
                doctor_name=dname,
                qty=float(qty),
                price=float(price),
                line_sum=float(lsum),
            )
        )

    visits = []
    for row in visits_res.result_rows:
        vid, vdate, author, comment, tsum, layer = row
        visits.append(
            VisitOut(
                visit_id=int(vid),
                visit_date=vdate,
                author=author,
                raw_comment=comment,
                total_sum=float(tsum),
                source_layer=layer,
                items=items_by_visit.get(int(vid), []),
            )
        )

    flags_out = [
        PatientFlagOut.model_validate(f)
        for f in sorted(profile.flags, key=lambda x: x.extracted_at, reverse=True)
    ]
    offers_out = [
        OfferOut(
            offer_id=o.offer_id,
            patient_id=o.patient_id,
            patient_name=summary.full_name,
            patient_phone=profile.phone,
            rfm_segment=summary.rfm_segment,
            ltv_total=summary.ltv_total,
            source_visit_id=o.source_visit_id,
            llm_provider=o.llm_provider,
            anonymized_prompt=o.anonymized_prompt,
            offer_text=o.offer_text,
            call_script=o.call_script,
            channel=o.channel,
            recommended_action=o.recommended_action or "call",
            priority=o.priority or "medium",
            ai_rationale=o.ai_rationale or o.trigger_reason,
            status=o.status,
            trigger_reason=o.trigger_reason,
            estimated_revenue=float(o.estimated_revenue or 0),
            created_at=o.created_at,
            approved_at=o.approved_at,
        )
        for o in sorted(profile.offers, key=lambda x: x.created_at, reverse=True)
    ]
    tasks_out = [
        CallTaskOut(
            task_id=t.task_id,
            patient_id=t.patient_id,
            patient_name=summary.full_name,
            patient_phone=profile.phone,
            rfm_segment=summary.rfm_segment,
            ltv_total=summary.ltv_total,
            offer_id=t.offer_id,
            reason=t.reason,
            financial_balance=float(t.financial_balance or 0),
            recommended_action=t.recommended_action or "call",
            priority=t.priority or "medium",
            ai_rationale=t.ai_rationale or t.reason,
            message_text=t.message_text or t.call_script,
            call_script=t.call_script,
            status=t.status,
            notes=t.notes,
            expected_revenue=float(t.expected_revenue or 0),
            created_at=t.created_at,
            updated_at=t.updated_at,
        )
        for t in sorted(profile.call_tasks, key=lambda x: x.created_at, reverse=True)
    ]

    return PatientDetailOut(
        profile=summary,
        admin_notes=profile.admin_notes,
        flags=flags_out,
        visits=visits,
        offers=offers_out,
        call_tasks=tasks_out,
    )


@router.post("/{patient_id}/generate-offer", response_model=CallTaskOut)
def generate_offer_and_task_for_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    profile = db.query(PatientProfile).filter(PatientProfile.patient_id == patient_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Пациент не найден")

    summary = _build_patient_summary(profile)
    if summary.is_dnd_active:
        raise HTTPException(
            status_code=400,
            detail=f"Пациент защищён флагом DND до {summary.do_not_disturb_until}",
        )

    existing_active = (
        db.query(CallTask)
        .filter(
            CallTask.patient_id == patient_id,
            CallTask.status.in_(["Новый", "В работе", "Не дозвон"]),
        )
        .first()
    )
    if existing_active:
        raise HTTPException(status_code=409, detail="Заявка уже создана")

    ch = get_ch_client()
    visits_res = ch.query(
        f"""
        SELECT visit_id, visit_date, raw_comment
        FROM {settings.CLICKHOUSE_DB}.v_all_visits
        WHERE patient_id = %(pid)s
        ORDER BY visit_date DESC, visit_id DESC
        LIMIT 1
        """,
        parameters={"pid": patient_id},
    )
    items_res = ch.query(
        f"""
        SELECT DISTINCT service_name, service_category
        FROM {settings.CLICKHOUSE_DB}.fact_visit_items
        WHERE patient_id = %(pid)s
        LIMIT 20
        """,
        parameters={"pid": patient_id},
    )

    latest_vid = int(visits_res.result_rows[0][0]) if visits_res.result_rows else None
    raw_comment = str(visits_res.result_rows[0][2] or "") if visits_res.result_rows else ""
    service_names = [str(r[0]) for r in items_res.result_rows]
    categories = {str(r[1]) for r in items_res.result_rows}

    has_implant = any("имплант" in s.lower() or "straumann" in s.lower() for s in service_names)
    hygiene_only = bool(categories) and categories.issubset({"Профгигиена", "Диагностика и осмотр", "Анестезия"})
    days_since = max(0, (date.today() - (profile.last_visit_date or date.today())).days)

    anon_prompt = build_anonymized_prompt(
        patient_id=profile.patient_id,
        gender=profile.gender,
        rfm_segment=profile.rfm_segment,
        ltv_total=float(profile.ltv_total or 0),
        days_since_last_visit=days_since,
        raw_comment=raw_comment or "Плановый персональный контакт с пациентом по истории лечения",
        services_summary=", ".join(service_names),
        known_name_parts=[profile.last_name or "", profile.first_name or "", profile.middle_name or ""],
        known_phone=profile.phone,
    )

    ai_res = analyze_visit_with_llm(
        anonymized_prompt=anon_prompt,
        raw_comment=raw_comment or "Плановый персональный контакт",
        ltv_total=float(profile.ltv_total or 0),
        days_since_last_visit=days_since,
        has_implant=has_implant,
        hygiene_only=hygiene_only,
        total_visits=int(profile.total_visits or 1),
    )

    rec_action = ai_res.get("recommended_action") or ("call" if float(profile.ltv_total or 0) >= 150000 else "message")
    prio = ai_res.get("priority") or ("high" if float(profile.ltv_total or 0) >= 150000 else "medium")
    offer_text = ai_res.get("offer_text") or (
        "Здравствуйте! С заботой напоминаем о плановом профилактическом осмотре в клинике «Ильфа». "
        "Будем рады подобрать удобное время для визита."
    )
    visit_date = visits_res.result_rows[0][1] if visits_res.result_rows else profile.last_visit_date
    call_script = build_call_script(
        ai_res,
        first_name=profile.first_name,
        visit_date=visit_date,
        services=get_visit_services(ch, patient_id, visit_date, latest_vid),
    )
    trigger_reason = ai_res.get("trigger_reason") or "Персональная рекомендация AI"
    ai_rationale = ai_res.get("ai_rationale") or ai_res.get("inferred_context") or trigger_reason
    est_rev = float(ai_res.get("estimated_revenue") or 8500.0)

    now = datetime.utcnow()
    offer = AiOffer(
        patient_id=profile.patient_id,
        source_visit_id=latest_vid,
        llm_provider=ai_res.get("llm_provider", "offline-rules"),
        anonymized_prompt=anon_prompt,
        offer_text=offer_text,
        call_script=call_script,
        channel="call_center" if rec_action == "call" else "whatsapp_xlsx",
        recommended_action=rec_action,
        priority=prio,
        ai_rationale=ai_rationale,
        status="Approved",
        trigger_reason=trigger_reason,
        estimated_revenue=est_rev,
        created_at=now,
        approved_at=now,
    )
    db.add(offer)
    db.flush()

    task = CallTask(
        patient_id=profile.patient_id,
        offer_id=offer.offer_id,
        reason=trigger_reason,
        financial_balance=summary.financial_balance,
        recommended_action=rec_action,
        priority=prio,
        ai_rationale=ai_rationale,
        message_text=offer_text,
        call_script=call_script,
        status="Новый",
        expected_revenue=est_rev,
        created_at=now,
        updated_at=now,
    )
    db.add(task)
    db.add(OfferPublication(offer_id=offer.offer_id, approved_at=now))
    db.commit()
    db.refresh(task)

    return CallTaskOut(
        task_id=task.task_id,
        patient_id=task.patient_id,
        patient_name=summary.full_name,
        patient_phone=profile.phone,
        rfm_segment=profile.rfm_segment,
        ltv_total=float(profile.ltv_total or 0),
        offer_id=task.offer_id,
        reason=task.reason,
        financial_balance=float(task.financial_balance or 0),
        recommended_action=task.recommended_action,
        priority=task.priority,
        ai_rationale=task.ai_rationale,
        message_text=task.message_text,
        call_script=task.call_script,
        status=task.status,
        notes=task.notes,
        expected_revenue=float(task.expected_revenue or 0),
        created_at=task.created_at,
        updated_at=task.updated_at,
    )
