import re
from typing import Iterable, Optional

PHONE_RE = re.compile(r"(?:\+?7|8)[\s\-\(\)]*(?:\d[\s\-\(\)]*){10}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CYRILLIC_FIO_RE = re.compile(
    r"\b[А-ЯЁ][а-яё]{1,25}\s+[А-ЯЁ][а-яё]{1,25}(?:\s+[А-ЯЁ][а-яё]{2,25})?\b"
)


def scrub_pii(
    text: str,
    known_name_parts: Optional[Iterable[str]] = None,
    known_phone: Optional[str] = None,
    patient_id: Optional[str] = None,
) -> str:
    """Removes personal identifiers (FIO, phones, emails) per 152-FZ before LLM inference."""
    if not text:
        return ""
    cleaned = text
    patient_token = f"[ПАЦИЕНТ {patient_id}]" if patient_id else "[ПАЦИЕНТ]"

    if known_phone:
        digits = re.sub(r"\D", "", known_phone)
        cleaned = cleaned.replace(known_phone, "[ТЕЛЕФОН]")
        if len(digits) >= 7:
            cleaned = cleaned.replace(digits[-7:], "[ТЕЛЕФОН]")

    if known_name_parts:
        for part in known_name_parts:
            p = (part or "").strip()
            if len(p) >= 2:
                cleaned = re.sub(rf"(?i)\b{re.escape(p)}\w*", patient_token, cleaned)

    cleaned = PHONE_RE.sub("[ТЕЛЕФОН]", cleaned)
    cleaned = EMAIL_RE.sub("[EMAIL]", cleaned)
    cleaned = CYRILLIC_FIO_RE.sub(patient_token, cleaned)
    if patient_id:
        cleaned = re.sub(rf"(?:{re.escape(patient_token)}\s*)+", f"{patient_token} ", cleaned).strip()
    else:
        cleaned = re.sub(r"(\[ПАЦИЕНТ\]\s*)+", "[ПАЦИЕНТ] ", cleaned).strip()
    return cleaned


def build_anonymized_prompt(
    patient_id: str,
    gender: Optional[str],
    rfm_segment: str,
    ltv_total: float,
    days_since_last_visit: int,
    raw_comment: str,
    services_summary: str,
    known_name_parts: Iterable[str],
    known_phone: Optional[str] = None,
) -> str:
    safe_comment = scrub_pii(
        raw_comment,
        known_name_parts=known_name_parts,
        known_phone=known_phone,
        patient_id=patient_id,
    )
    safe_services = scrub_pii(
        services_summary,
        known_name_parts=known_name_parts,
        known_phone=known_phone,
        patient_id=patient_id,
    )
    return (
        f"Контур 152-ФЗ (ПДн удалены).\n"
        f"patient_id: {patient_id} | Пол: {gender or 'не указан'} | Сегмент RFM: {rfm_segment} | "
        f"LTV: {ltv_total:.0f} руб. | Дней с визита: {days_since_last_visit}.\n"
        f"Услуги визита: {safe_services or 'Консультация'}.\n"
        f"Обезличенный комментарий врача: {safe_comment or 'Без комментариев'}."
    )
