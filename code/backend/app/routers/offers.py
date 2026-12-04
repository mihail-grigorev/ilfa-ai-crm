from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
import io
from sqlalchemy import case, func
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.db.clickhouse import get_ch_client, get_visit_services
from app.db.postgres import get_db
from app.models import AiOffer, CallTask, ExportLog, OfferPublication, PatientFlag, PatientProfile, User
from app.schemas import (
    BulkApproveRequest,
    BulkApproveResponse,
    GenerateSegmentOffersRequest,
    GenerateSegmentOffersResponse,
    OfferOut,
    OffersSummaryOut,
    OfferUpdateRequest,
)
from app.services.auth import require_roles
from app.services.call_script import build_call_script
from app.services.etl import build_excel_bytes
from app.services.llm_service import analyze_visit_with_llm
from app.services.pii_guard import build_anonymized_prompt

router = APIRouter(prefix="/offers", tags=["Offers"])


def _to_offer_out(o: AiOffer) -> OfferOut:
    p = o.patient
    full_name = " ".join(filter(None, [p.last_name, p.first_name, p.middle_name])) if p else o.patient_id
    return OfferOut(
        offer_id=o.offer_id,
        patient_id=o.patient_id,
        patient_name=full_name,
        patient_phone=p.phone if p else "",
        rfm_segment=p.rfm_segment if p else "",
        ltv_total=float(p.ltv_total or 0) if p else 0.0,
        source_visit_id=o.source_visit_id,
        llm_provider=o.llm_provider,
        anonymized_prompt=o.anonymized_prompt,
        offer_text=o.offer_text,
        call_script=o.call_script,
        channel=o.channel,
        recommended_action=o.recommended_action or ("call" if o.channel == "call_center" else "message"),
        priority=o.priority or "medium",
        ai_rationale=o.ai_rationale or o.trigger_reason,
        status=o.status,
        trigger_reason=o.trigger_reason,
        estimated_revenue=float(o.estimated_revenue or 0),
        created_at=o.created_at,
        approved_at=o.approved_at,
    )


def _ensure_call_task_for_offer(db: Session, offer: AiOffer) -> bool:
    existing_task = db.query(CallTask).filter(CallTask.offer_id == offer.offer_id).first()
    if existing_task:
        return False

    profile = offer.patient or db.query(PatientProfile).filter(PatientProfile.patient_id == offer.patient_id).first()
    latest_flag = (
        db.query(PatientFlag)
        .filter(PatientFlag.patient_id == offer.patient_id)
        .order_by(PatientFlag.extracted_at.desc())
        .first()
    )
    is_vip = bool(profile and float(profile.ltv_total or 0) >= 150000)
    is_unfinished = bool(latest_flag and latest_flag.unfinished_treatment)
    balance = float(latest_flag.financial_balance or 0) if latest_flag else 0.0

    rec_action = offer.recommended_action or ("call" if (is_vip or is_unfinished or offer.channel == "call_center") else "message")
    prio = offer.priority or ("high" if (is_vip or is_unfinished) else "normal")
    rationale = offer.ai_rationale or offer.trigger_reason or "Персональная рекомендация по истории визитов"

    db.add(
        CallTask(
            patient_id=offer.patient_id,
            offer_id=offer.offer_id,
            reason=offer.trigger_reason or "Одобренный AI-оффер",
            financial_balance=balance,
            recommended_action=rec_action,
            priority=prio,
            ai_rationale=rationale,
            message_text=offer.offer_text,
            call_script=offer.call_script or offer.offer_text,
            status="Новый",
            expected_revenue=float(offer.estimated_revenue or 0),
        )
    )
    return True


@router.get("/summary", response_model=OffersSummaryOut)
def get_offers_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["director"])),
):
    total = db.query(func.count(AiOffer.offer_id)).scalar() or 0
    draft = db.query(func.count(AiOffer.offer_id)).filter(AiOffer.status == "Draft").scalar() or 0
    approved = db.query(func.count(AiOffer.offer_id)).filter(AiOffer.status == "Approved").scalar() or 0
    rejected = db.query(func.count(AiOffer.offer_id)).filter(AiOffer.status == "Rejected").scalar() or 0
    call_rec = db.query(func.count(AiOffer.offer_id)).filter(AiOffer.recommended_action == "call", AiOffer.status != "Rejected").scalar() or 0
    msg_rec = db.query(func.count(AiOffer.offer_id)).filter(AiOffer.recommended_action == "message", AiOffer.status != "Rejected").scalar() or 0
    high_prio = db.query(func.count(AiOffer.offer_id)).filter(AiOffer.priority == "high", AiOffer.status != "Rejected").scalar() or 0
    pot_rev = db.query(func.coalesce(func.sum(AiOffer.estimated_revenue), 0)).filter(AiOffer.status != "Rejected").scalar() or 0
    return OffersSummaryOut(
        total=int(total),
        draft=int(draft),
        approved=int(approved),
        rejected=int(rejected),
        call_recommended=int(call_rec),
        message_recommended=int(msg_rec),
        high_priority=int(high_prio),
        potential_revenue=float(pot_rev),
    )


@router.get("", response_model=List[OfferOut])
def list_offers(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    recommended_action: Optional[str] = Query(default=None, alias="action"),
    priority: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["director"])),
):
    q = db.query(AiOffer).options(joinedload(AiOffer.patient))
    if status_filter and status_filter != "ALL":
        q = q.filter(AiOffer.status == status_filter)
    if recommended_action and recommended_action != "ALL":
        q = q.filter(AiOffer.recommended_action == recommended_action)
    if priority and priority != "ALL":
        q = q.filter(AiOffer.priority == priority)
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.join(AiOffer.patient).filter(
            (PatientProfile.last_name.ilike(like))
            | (PatientProfile.first_name.ilike(like))
            | (PatientProfile.phone.ilike(like))
            | (AiOffer.trigger_reason.ilike(like))
        )
    prio_order = case((AiOffer.priority == "high", 0), (AiOffer.priority == "medium", 1), else_=2)
    offers = q.order_by(prio_order, AiOffer.created_at.desc()).offset(offset).limit(limit).all()
    return [_to_offer_out(o) for o in offers]


@router.post("/generate-segment", response_model=GenerateSegmentOffersResponse)
def generate_offers_for_segment(
    payload: GenerateSegmentOffersRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["director"])),
):
    q = db.query(PatientProfile).order_by(PatientProfile.ltv_total.desc())
    if payload.rfm_segment and payload.rfm_segment != "ALL":
        q = q.filter(PatientProfile.rfm_segment == payload.rfm_segment)
    candidates = q.limit(payload.limit * 3).all()

    existing_active = {
        row[0]
        for row in db.query(AiOffer.patient_id).filter(AiOffer.status.in_(("Draft", "Approved"))).all()
    }
    today = date.today()
    ch = get_ch_client()

    generated_count = 0
    skipped_dnd = 0
    skipped_existing = 0

    for p in candidates:
        if generated_count >= payload.limit:
            break
        if p.patient_id in existing_active:
            skipped_existing += 1
            continue

        latest_flag = (
            db.query(PatientFlag)
            .filter(PatientFlag.patient_id == p.patient_id)
            .order_by(PatientFlag.extracted_at.desc())
            .first()
        )
        if latest_flag and latest_flag.do_not_disturb_until and latest_flag.do_not_disturb_until >= today:
            skipped_dnd += 1
            continue

        days_since = max(0, (today - (p.last_visit_date or today)).days)
        full_name = " ".join(filter(None, [p.last_name, p.first_name, p.middle_name]))
        items_res = ch.query(
            f"SELECT DISTINCT service_name, service_category FROM {settings.CLICKHOUSE_DB}.fact_visit_items WHERE patient_id = %(pid)s LIMIT 15",
            parameters={"pid": p.patient_id},
        )
        service_names = [str(r[0]) for r in items_res.result_rows]
        categories = {str(r[1]) for r in items_res.result_rows}
        has_implant = any("имплант" in s.lower() or "straumann" in s.lower() for s in service_names)
        hygiene_only = bool(categories) and categories.issubset({"Профгигиена", "Диагностика и осмотр", "Анестезия"})

        anon_prompt = build_anonymized_prompt(
            patient_id=p.patient_id,
            gender=p.gender,
            rfm_segment=p.rfm_segment,
            ltv_total=float(p.ltv_total or 0),
            days_since_last_visit=days_since,
            raw_comment=(latest_flag.inferred_context if latest_flag else "") or f"Сегмент: {p.rfm_segment}",
            services_summary=", ".join(service_names),
            known_name_parts=[p.last_name or "", p.first_name or "", p.middle_name or ""],
            known_phone=p.phone,
        )
        ai_res = analyze_visit_with_llm(
            anonymized_prompt=anon_prompt,
            raw_comment=(latest_flag.inferred_context if latest_flag else "") or "",
            ltv_total=float(p.ltv_total or 0),
            days_since_last_visit=days_since,
            has_implant=has_implant,
            hygiene_only=hygiene_only,
            total_visits=int(p.total_visits or 1),
        )

        rec_action = ai_res.get("recommended_action") or ("call" if float(p.ltv_total or 0) >= 150000 else "message")
        prio = ai_res.get("priority") or ("high" if float(p.ltv_total or 0) >= 150000 else "normal")
        offer_text = ai_res.get("offer_text") or (
            "Здравствуйте! С заботой напоминаем о плановом профилактическом осмотре в клинике «Ильфа». "
            "Подберём для вас удобное время визита."
        )
        call_script = build_call_script(
            ai_res,
            first_name=p.first_name,
            visit_date=p.last_visit_date,
            services=get_visit_services(ch, p.patient_id, p.last_visit_date),
        )
        trigger_reason = ai_res.get("trigger_reason") or f"Сегмент: {p.rfm_segment}"
        ai_rationale = ai_res.get("ai_rationale") or ai_res.get("inferred_context") or trigger_reason

        db.add(
            AiOffer(
                patient_id=p.patient_id,
                llm_provider=ai_res.get("llm_provider", "offline-rules"),
                anonymized_prompt=anon_prompt,
                offer_text=offer_text,
                call_script=call_script,
                channel="call_center" if rec_action == "call" else "whatsapp_xlsx",
                recommended_action=rec_action,
                priority=prio,
                ai_rationale=ai_rationale,
                status="Draft",
                trigger_reason=trigger_reason,
                estimated_revenue=float(ai_res.get("estimated_revenue") or 8500.0),
                created_at=datetime.utcnow(),
            )
        )
        existing_active.add(p.patient_id)
        generated_count += 1

    db.commit()
    return GenerateSegmentOffersResponse(
        generated_count=generated_count,
        skipped_dnd=skipped_dnd,
        skipped_existing=skipped_existing,
    )


def _get_active_dnd_until(db: Session, patient_id: str) -> Optional[date]:
    today = date.today()
    latest_flag = (
        db.query(PatientFlag)
        .filter(PatientFlag.patient_id == patient_id)
        .order_by(PatientFlag.extracted_at.desc())
        .first()
    )
    if latest_flag and latest_flag.do_not_disturb_until and latest_flag.do_not_disturb_until >= today:
        return latest_flag.do_not_disturb_until
    return None


@router.post("/approve-bulk", response_model=BulkApproveResponse)
def approve_bulk_offers(
    payload: BulkApproveRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["director"])),
):
    q = db.query(AiOffer).options(joinedload(AiOffer.patient)).filter(AiOffer.status == "Draft")
    if payload.recommended_action and payload.recommended_action != "ALL":
        q = q.filter(AiOffer.recommended_action == payload.recommended_action)
    if payload.priority and payload.priority != "ALL":
        q = q.filter(AiOffer.priority == payload.priority)

    offers = (
        q.order_by(AiOffer.created_at.desc(), AiOffer.offer_id)
        .limit(payload.limit)
        .with_for_update(of=AiOffer)
        .all()
    )
    now = datetime.utcnow()
    approved_count = 0
    tasks_created = 0
    for offer in offers:
        if _get_active_dnd_until(db, offer.patient_id) is not None:
            continue
        offer.status = "Approved"
        offer.approved_at = now
        db.add(OfferPublication(offer_id=offer.offer_id, approved_at=now))
        approved_count += 1
        if _ensure_call_task_for_offer(db, offer):
            tasks_created += 1

    db.commit()
    return BulkApproveResponse(approved_count=approved_count, tasks_created=tasks_created)


@router.patch("/{offer_id}", response_model=OfferOut)
def update_offer(
    offer_id: UUID,
    payload: OfferUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["director"])),
):
    offer = db.query(AiOffer).filter(AiOffer.offer_id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Оффер не найден")

    if payload.offer_text is not None:
        offer.offer_text = payload.offer_text
    if payload.call_script is not None:
        offer.call_script = payload.call_script
    if payload.channel is not None:
        offer.channel = payload.channel
    if payload.recommended_action is not None:
        offer.recommended_action = payload.recommended_action
        offer.channel = "call_center" if payload.recommended_action == "call" else "whatsapp_xlsx"

    db.commit()
    db.refresh(offer)
    return _to_offer_out(offer)


@router.post("/{offer_id}/approve", response_model=OfferOut)
def approve_offer(
    offer_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["director"])),
):
    offer = db.query(AiOffer).filter(AiOffer.offer_id == offer_id).with_for_update().first()
    if not offer:
        raise HTTPException(status_code=404, detail="Оффер не найден")

    dnd_until = _get_active_dnd_until(db, offer.patient_id)
    if dnd_until is not None:
        raise HTTPException(
            status_code=400,
            detail=f"Пациент защищён флагом DND до {dnd_until}. Одобрение запрещено.",
        )

    if offer.status != "Approved":
        offer.status = "Approved"
        offer.approved_at = datetime.utcnow()
        db.add(OfferPublication(offer_id=offer.offer_id, approved_at=offer.approved_at))
    _ensure_call_task_for_offer(db, offer)

    db.commit()
    db.refresh(offer)
    return _to_offer_out(offer)


@router.post("/{offer_id}/reject", response_model=OfferOut)
def reject_offer(
    offer_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["director"])),
):
    offer = db.query(AiOffer).filter(AiOffer.offer_id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=404, detail="Оффер не найден")

    offer.status = "Rejected"
    db.commit()
    db.refresh(offer)
    return _to_offer_out(offer)


@router.get("/export")
def export_approved_offers_xlsx(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["director"])),
):
    offers = (
        db.query(AiOffer)
        .options(joinedload(AiOffer.patient))
        .filter(AiOffer.status == "Approved")
        .order_by(AiOffer.approved_at.desc())
        .all()
    )
    offers = [o for o in offers if _get_active_dnd_until(db, o.patient_id) is None]
    if not offers:
        raise HTTPException(
            status_code=404,
            detail="Нет одобренных офферов для экспорта (черновики в рассылку не выгружаются)",
        )

    headers = [
        "ID пациента",
        "ФИО",
        "Телефон",
        "RFM-сегмент",
        "LTV (руб.)",
        "Причина / Триггер",
        "Канал",
        "Статус",
        "Текст оффера для рассылки",
        "Оценочная выручка (руб.)",
    ]
    rows = []
    for o in offers:
        p = o.patient
        fio = " ".join(filter(None, [p.last_name, p.first_name, p.middle_name])) if p else o.patient_id
        rows.append(
            [
                o.patient_id,
                fio,
                p.phone if p else "",
                p.rfm_segment if p else "",
                float(p.ltv_total or 0) if p else 0.0,
                o.trigger_reason or "",
                o.channel,
                o.status,
                o.offer_text,
                float(o.estimated_revenue or 0),
            ]
        )

    file_name = f"ilfa_offers_mailing_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.xlsx"
    xlsx_bytes = build_excel_bytes("Рассылка_офферы", headers, rows)
    db.add(
        ExportLog(
            report_type="offers_mailing",
            created_by_role=current_user.role,
            created_by_email=current_user.email,
            rows_count=len(rows),
            file_name=file_name,
        )
    )
    db.commit()

    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )
