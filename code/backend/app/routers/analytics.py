from datetime import datetime
import io
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.db.clickhouse import get_ch_client
from app.db.postgres import get_db
from app.models import AiOffer, CallTask, ExportLog, PatientFlag, PatientProfile, User
from app.schemas import AnalyticsOverviewOut
from app.services.auth import require_roles
from app.services.etl import build_multi_sheet_excel

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _compute_analytics(db: Session) -> AnalyticsOverviewOut:
    ch = get_ch_client()

    monthly_res = ch.query(
        f"""
        SELECT
            formatDateTime(toStartOfMonth(visit_date), '%Y-%m') AS month,
            sum(total_sum) AS revenue,
            count() AS visits
        FROM {settings.CLICKHOUSE_DB}.v_all_visits
        GROUP BY month
        ORDER BY month ASC
        """
    )
    monthly_revenue = [
        {"month": str(r[0]), "revenue": float(r[1] or 0), "visits": int(r[2] or 0)}
        for r in monthly_res.result_rows
    ]

    totals_res = ch.query(
        f"""
        SELECT
            sum(total_sum),
            count(),
            countIf(is_empty_visit = 1)
        FROM {settings.CLICKHOUSE_DB}.v_all_visits
        """
    )
    total_revenue = float(totals_res.result_rows[0][0] or 0) if totals_res.result_rows else 0.0
    total_visits = int(totals_res.result_rows[0][1] or 0) if totals_res.result_rows else 0
    empty_visits = int(totals_res.result_rows[0][2] or 0) if totals_res.result_rows else 0
    paid_visits = max(0, total_visits - empty_visits)
    avg_check = round(total_revenue / paid_visits, 2) if paid_visits else 0.0
    empty_visits_rate = round((empty_visits / total_visits) * 100, 1) if total_visits else 0.0

    top_srv_res = ch.query(
        f"""
        SELECT
            service_name,
            any(service_category) AS category,
            sum(line_sum) AS revenue,
            sum(qty) AS count
        FROM {settings.CLICKHOUSE_DB}.fact_visit_items
        GROUP BY service_name
        ORDER BY revenue DESC
        LIMIT 8
        """
    )
    top_services = [
        {"service_name": str(r[0]), "category": str(r[1]), "revenue": float(r[2] or 0), "count": int(r[3] or 0)}
        for r in top_srv_res.result_rows
    ]

    top_cat_res = ch.query(
        f"""
        SELECT
            service_category,
            sum(line_sum) AS revenue,
            count() AS items_count
        FROM {settings.CLICKHOUSE_DB}.fact_visit_items
        GROUP BY service_category
        ORDER BY revenue DESC
        """
    )
    top_categories = [
        {"category": str(r[0]), "revenue": float(r[1] or 0), "count": int(r[2] or 0)}
        for r in top_cat_res.result_rows
    ]

    top_doc_res = ch.query(
        f"""
        SELECT
            doctor_name,
            sum(line_sum) AS revenue,
            uniqExact(visit_id) AS visits_count
        FROM {settings.CLICKHOUSE_DB}.fact_visit_items
        GROUP BY doctor_name
        ORDER BY revenue DESC
        LIMIT 8
        """
    )
    top_doctors = [
        {"doctor_name": str(r[0]), "revenue": float(r[1] or 0), "visits_count": int(r[2] or 0)}
        for r in top_doc_res.result_rows
    ]

    # Implant & hygiene-only cohort counts from ClickHouse
    cohort_res = ch.query(
        f"""
        SELECT
            countIf(has_imp > 0) AS implant_patients,
            countIf(has_hyg > 0 AND has_other = 0) AS hygiene_only_patients
        FROM (
            SELECT
                patient_id,
                countIf(service_category = 'Имплантация и хирургия' AND (positionCaseInsensitive(service_name, 'имплант') > 0 OR positionCaseInsensitive(service_name, 'straumann') > 0 OR positionCaseInsensitive(service_name, 'костн') > 0)) AS has_imp,
                countIf(service_category = 'Профгигиена') AS has_hyg,
                countIf(service_category NOT IN ('Профгигиена', 'Диагностика и осмотр', 'Анестезия')) AS has_other
            FROM {settings.CLICKHOUSE_DB}.fact_visit_items
            GROUP BY patient_id
        )
        """
    )
    implant_patients_count = int(cohort_res.result_rows[0][0] or 0) if cohort_res.result_rows else 0
    hygiene_only_count = int(cohort_res.result_rows[0][1] or 0) if cohort_res.result_rows else 0

    profiles = db.query(PatientProfile).all()
    total_patients = len(profiles)
    avg_ltv = round(sum(float(p.ltv_total or 0) for p in profiles) / total_patients, 2) if total_patients else 0.0
    churn_risk_count = sum(1 for p in profiles if "Риск" in (p.rfm_segment or "") or "риск" in (p.rfm_segment or ""))
    one_time_churned_count = sum(1 for p in profiles if "Разовые" in (p.rfm_segment or ""))

    unfinished_pids = {
        row[0]
        for row in db.query(PatientFlag.patient_id).filter(PatientFlag.unfinished_treatment == True).all()
    }

    rfm_counts = {}
    for p in profiles:
        seg = p.rfm_segment or "Прочие"
        rfm_counts[seg] = rfm_counts.get(seg, 0) + 1
    rfm_distribution = sorted(
        [{"segment": k, "count": v} for k, v in rfm_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )

    offers = db.query(AiOffer).all()
    tasks = db.query(CallTask).all()
    in_work_tasks = [t for t in tasks if t.status == "В работе"]
    booked_tasks = [t for t in tasks if t.status == "Записан в МИС"]

    conversion = round((len(booked_tasks) / len(tasks)) * 100, 1) if tasks else 0.0
    recovered_revenue = sum(float(t.expected_revenue or 0) for t in booked_tasks)
    potential_recovery_revenue = sum(
        float(o.estimated_revenue or 0) for o in offers if o.status in ("Draft", "Approved")
    )

    return_funnel = [
        {"stage": "Создано заявок", "count": len(tasks)},
        {"stage": "В работе", "count": len(in_work_tasks)},
        {"stage": "Записан в МИС", "count": len(booked_tasks)},
    ]

    return AnalyticsOverviewOut(
        total_revenue=round(total_revenue, 2),
        avg_ltv=avg_ltv,
        avg_check=avg_check,
        churn_risk_count=churn_risk_count,
        one_time_churned_count=one_time_churned_count,
        unfinished_count=len(unfinished_pids),
        implant_patients_count=implant_patients_count,
        hygiene_only_count=hygiene_only_count,
        empty_visits=empty_visits,
        empty_visits_rate=empty_visits_rate,
        potential_recovery_revenue=round(potential_recovery_revenue, 2),
        call_conversion_rate=conversion,
        recovered_revenue=round(recovered_revenue, 2),
        total_patients=total_patients,
        total_visits=total_visits,
        monthly_revenue=monthly_revenue,
        rfm_distribution=rfm_distribution,
        top_services=top_services,
        top_categories=top_categories,
        top_doctors=top_doctors,
        return_funnel=return_funnel,
    )


@router.get("/overview", response_model=AnalyticsOverviewOut)
def get_analytics_overview(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(["director"])),
):
    return _compute_analytics(db)


@router.get("/export")
def export_financial_report_xlsx(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["director"])),
):
    data = _compute_analytics(db)

    kpi_rows = [
        ["Общая выручка клиники (руб.)", data.total_revenue],
        ["Всего пациентов", data.total_patients],
        ["Всего визитов", data.total_visits],
        ["Пустые визиты (0 руб.)", f"{data.empty_visits} ({data.empty_visits_rate}%)"],
        ["Средний LTV пациента (руб.)", data.avg_ltv],
        ["Средний чек платного визита (руб.)", data.avg_check],
        ["Пациенты в риске оттока", data.churn_risk_count],
        ["Разовые пациенты (пришли 1 раз и пропали)", data.one_time_churned_count],
        ["Незавершённое лечение (пациентов)", data.unfinished_count],
        ["Пациенты с имплантами", data.implant_patients_count],
        ["Только гигиена (потенциал чекапа)", data.hygiene_only_count],
        ["Потенциал возврата по AI-офферам (руб.)", data.potential_recovery_revenue],
        ["Конверсия колл-центра (%)", data.call_conversion_rate],
        ["Возвращённая выручка (руб.)", data.recovered_revenue],
    ]

    monthly_rows = [[m["month"], m["revenue"], m["visits"]] for m in data.monthly_revenue]
    cat_rows = [[c["category"], c["revenue"], c["count"]] for c in data.top_categories]
    srv_rows = [[s["service_name"], s["category"], s["revenue"], s["count"]] for s in data.top_services]
    doc_rows = [[d["doctor_name"], d["revenue"], d["visits_count"]] for d in data.top_doctors]
    rfm_rows = [[r["segment"], r["count"]] for r in data.rfm_distribution]

    file_name = f"ilfa_financial_report_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.xlsx"
    xlsx_bytes = build_multi_sheet_excel(
        [
            ("Сводка_KPI", ["Показатель", "Значение"], kpi_rows),
            ("Сезонность", ["Месяц", "Выручка (руб.)", "Визитов"], monthly_rows),
            ("Категории_услуг", ["Категория", "Выручка (руб.)", "Позиций"], cat_rows),
            ("ТОП_услуги", ["Услуга", "Категория", "Выручка (руб.)", "Кол-во"], srv_rows),
            ("ТОП_врачи", ["Врач", "Выручка (руб.)", "Визитов"], doc_rows),
            ("RFM_сегменты", ["Сегмент", "Пациентов"], rfm_rows),
        ]
    )
    db.add(
        ExportLog(
            report_type="financial_report",
            created_by_role=current_user.role,
            created_by_email=current_user.email,
            rows_count=len(monthly_rows) + len(srv_rows),
            file_name=file_name,
        )
    )
    db.commit()

    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )
