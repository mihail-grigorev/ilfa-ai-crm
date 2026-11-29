from datetime import date, datetime
import io
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import case, func
from sqlalchemy.orm import Session, joinedload

from app.db.postgres import get_db
from app.models import CallTask, ExportLog, PatientFlag, PatientProfile, User
from app.schemas import CallCenterSummaryOut, CallTaskOut, CallTaskUpdateRequest
from app.services.auth import require_roles
from app.services.etl import build_excel_bytes

router = APIRouter(prefix="/call-center", tags=["Call Center"])


def _to_task_out(t: CallTask) -> CallTaskOut:
    p = t.patient
    full_name = " ".join(filter(None, [p.last_name, p.first_name, p.middle_name])) if p else t.patient_id
    return CallTaskOut(
        task_id=t.task_id,
        patient_id=t.patient_id,
        patient_name=full_name,
        patient_phone=p.phone if p else "",
        rfm_segment=p.rfm_segment if p else "",
        ltv_total=float(p.ltv_total or 0) if p else 0.0,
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


@router.get("/summary", response_model=CallCenterSummaryOut)
def get_call_center_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["operator", "marketer", "director"])),
):
    total = db.query(func.count(CallTask.task_id)).scalar() or 0
    to_call = db.query(func.count(CallTask.task_id)).filter(CallTask.recommended_action == "call", CallTask.status != "Записан в МИС").scalar() or 0
    to_message = db.query(func.count(CallTask.task_id)).filter(CallTask.recommended_action == "message", CallTask.status != "Записан в МИС").scalar() or 0
    high_prio = db.query(func.count(CallTask.task_id)).filter(CallTask.priority == "high", CallTask.status != "Записан в МИС").scalar() or 0
    in_work = db.query(func.count(CallTask.task_id)).filter(CallTask.status == "В работе").scalar() or 0
    booked = db.query(func.count(CallTask.task_id)).filter(CallTask.status == "Записан в МИС").scalar() or 0
    booked_rev = db.query(func.coalesce(func.sum(CallTask.expected_revenue), 0)).filter(CallTask.status == "Записан в МИС").scalar() or 0
    return CallCenterSummaryOut(
        total=int(total),
        to_call=int(to_call),
        to_message=int(to_message),
        high_priority=int(high_prio),
        in_work=int(in_work),
        booked=int(booked),
        booked_revenue=float(booked_rev),
    )


@router.get("/tasks", response_model=List[CallTaskOut])
def list_call_tasks(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    recommended_action: Optional[str] = Query(default=None, alias="action"),
    priority: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["operator", "marketer", "director"])),
):
    q = db.query(CallTask).options(joinedload(CallTask.patient))
    if status_filter and status_filter != "ALL":
        q = q.filter(CallTask.status == status_filter)
    if recommended_action and recommended_action != "ALL":
        q = q.filter(CallTask.recommended_action == recommended_action)
    if priority and priority != "ALL":
        q = q.filter(CallTask.priority == priority)
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.join(CallTask.patient).filter(
            (PatientProfile.last_name.ilike(like))
            | (PatientProfile.first_name.ilike(like))
            | (PatientProfile.phone.ilike(like))
            | (CallTask.reason.ilike(like))
        )
    prio_order = case((CallTask.priority == "high", 0), (CallTask.priority == "medium", 1), else_=2)
    tasks = q.order_by(prio_order, CallTask.created_at.desc()).offset(offset).limit(limit).all()
    return [_to_task_out(t) for t in tasks]


@router.patch("/tasks/{task_id}", response_model=CallTaskOut)
def update_call_task(
    task_id: UUID,
    payload: CallTaskUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["operator", "director"])),
):
    task = db.query(CallTask).filter(CallTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Задача обзвона не найдена")

    if payload.status is not None:
        task.status = payload.status
    if payload.notes is not None:
        task.notes = payload.notes
    if payload.expected_revenue is not None:
        task.expected_revenue = float(payload.expected_revenue)
    task.assigned_operator_id = current_user.id
    task.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(task)
    return _to_task_out(task)


@router.get("/export")
def export_call_list_xlsx(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["operator", "marketer", "director"])),
):
    today = date.today()
    tasks = db.query(CallTask).options(joinedload(CallTask.patient)).order_by(CallTask.created_at.desc()).all()
    dnd_pids = {
        row[0]
        for row in db.query(PatientFlag.patient_id)
        .filter(PatientFlag.do_not_disturb_until >= today)
        .all()
    }
    tasks = [t for t in tasks if t.patient_id not in dnd_pids]
    headers = [
        "ID пациента",
        "ФИО",
        "Телефон",
        "RFM-сегмент",
        "LTV (руб.)",
        "Причина обзвона",
        "Остаток / Баланс (руб.)",
        "Статус",
        "AI-скрипт звонка",
        "Комментарий оператора",
    ]
    rows = []
    for t in tasks:
        p = t.patient
        fio = " ".join(filter(None, [p.last_name, p.first_name, p.middle_name])) if p else t.patient_id
        rows.append(
            [
                t.patient_id,
                fio,
                p.phone if p else "",
                p.rfm_segment if p else "",
                float(p.ltv_total or 0) if p else 0.0,
                t.reason,
                float(t.financial_balance or 0),
                t.status,
                t.call_script,
                t.notes or "",
            ]
        )

    file_name = f"ilfa_call_list_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.xlsx"
    xlsx_bytes = build_excel_bytes("Лист_обзвона", headers, rows)
    db.add(
        ExportLog(
            report_type="call_list",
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
