import hashlib
import hmac
import re
from typing import Iterable, Optional

from app.config import settings

# Matches +7/8 + 10 digits OR standalone 10-digit mobile/landline numbers (e.g. 9991234567, (999) 123-45-67)
PHONE_FULL_RE = re.compile(r"(?<!\d)(?:\+?7|8)[\s\-\(\)]*(?:\d[\s\-\(\)]*){10}(?!\d)")
PHONE_10_RE = re.compile(r"(?<!\d)\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# Capitalized FIO (2 or 3 words)
CYRILLIC_FIO_RE = re.compile(
    r"\b([А-ЯЁ][а-яё]{1,25})\s+([А-ЯЁ][а-яё]{1,25})(?:\s+([А-ЯЁ][а-яё]{2,25}))?\b"
)
# Surname + initials in any case (e.g. "иванова м.п.", "Иванов А. А.", "петров и.с.")
SURNAME_INITIALS_RE = re.compile(
    r"\b([а-яёА-ЯЁ]{2,25})\s+([а-яёА-ЯЁ]\.\s*[а-яёА-ЯЁ]\.?)",
    re.UNICODE,
)

# Medical, clinical, and service phrases that must NOT trigger false-positive FIO masking
MEDICAL_STOP_WORDS = {
    "ждем", "ждём", "вас", "коронка", "коронки", "коронку", "циркониевая", "циркониевой",
    "керамическая", "временная", "постоянная", "имплант", "импланта", "имплантат",
    "straumann", "osstem", "профгигиена", "гигиена", "чистка", "airflow", "осмотр",
    "прием", "приём", "консультация", "врач", "врача", "доктор", "клиника", "клиники",
    "ильфа", "лечение", "кариеса", "кариес", "пульпит", "периодонтит", "канал", "каналы",
    "пломба", "пломбы", "реставрация", "удаление", "слепки", "сканирование", "снимок",
    "томография", "анестезия", "эпинефрин", "эпинефрином", "остаток", "списать",
    "работа", "работу", "примерка", "фиксация", "контроль", "рекомендована", "плановая",
    "через", "месяцев", "года", "неделю", "уважаемый", "уважаемая", "здравствуйте",
    "добрый", "день", "спасибо", "пожалуйста", "отложений", "зубных", "зуба", "зубов",
    "челюсть", "полости", "рта", "командировке", "беспокоить", "просил", "просила",
}


def pseudonymize_patient_id(normalized_fio: str) -> str:
    """Deterministic HMAC-SHA256 pseudonym for patient_id using secret PII_HASH_SALT."""
    norm = (normalized_fio or "").strip() or "unknown_patient"
    digest = hmac.new(
        settings.PII_HASH_SALT.encode("utf-8"),
        norm.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return digest[:16]


def _is_medical_phrase(words: Iterable[str]) -> bool:
    for w in words:
        if w.lower().strip(".,:;!?") in MEDICAL_STOP_WORDS:
            return True
    return False


def scrub_pii(
    text: str,
    known_name_parts: Optional[Iterable[str]] = None,
    known_phone: Optional[str] = None,
    patient_id: Optional[str] = None,
) -> str:
    """Removes personal identifiers (FIO, initials, 10/11-digit phones, emails) per 152-FZ before LLM inference."""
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
            if len(p) >= 2 and p.lower() not in MEDICAL_STOP_WORDS:
                cleaned = re.sub(rf"(?i)\b{re.escape(p)}\w*", patient_token, cleaned)

    cleaned = PHONE_FULL_RE.sub("[ТЕЛЕФОН]", cleaned)
    cleaned = PHONE_10_RE.sub("[ТЕЛЕФОН]", cleaned)
    cleaned = EMAIL_RE.sub("[EMAIL]", cleaned)

    def _replace_initials(m: re.Match) -> str:
        surname = m.group(1)
        if surname.lower() in MEDICAL_STOP_WORDS:
            return m.group(0)
        return patient_token

    cleaned = SURNAME_INITIALS_RE.sub(_replace_initials, cleaned)

    def _replace_fio(m: re.Match) -> str:
        parts = [g for g in m.groups() if g]
        if _is_medical_phrase(parts):
            return m.group(0)
        return patient_token

    cleaned = CYRILLIC_FIO_RE.sub(_replace_fio, cleaned)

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
