from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any


def build_call_script(
    analysis: Mapping[str, Any],
    *,
    first_name: str,
    visit_date: date | None,
    categories: Iterable[str],
) -> str:
    """Use known visit details locally when the generated script is missing or templated."""
    generated = str(analysis.get("call_script") or "").strip()
    if generated and analysis.get("llm_provider") != "offline-rules":
        return generated

    reason = str(analysis.get("trigger_reason") or "").casefold()
    service_categories = set(categories)
    name = first_name.strip()
    prefix = f"{name}, " if name else ""

    if analysis.get("unfinished_treatment") or "незаверш" in reason:
        if "Ортодонтия" in service_categories:
            purpose = "звоню, чтобы подобрать время для продолжения лечения у ортодонта. Вам удобнее в будни или в выходные?"
        elif "Ортопедия и коронки" in service_categories:
            purpose = "звоню по поводу следующего этапа у стоматолога-ортопеда. Подобрать время для приёма?"
        else:
            purpose = "звоню, чтобы уточнить, удобно ли вам записаться на следующий этап лечения. В какой день вам было бы комфортно прийти?"
    elif "имплант" in reason:
        purpose = "хочу предложить контрольный приём у врача после имплантации. Подобрать удобное время?"
    elif "только гигиена" in reason:
        purpose = "после профгигиены можем подобрать время для профилактического осмотра. Вам это сейчас актуально?"
    elif "пришёл 1 раз" in reason:
        purpose = "как вы себя чувствовали после первого приёма у нас? Если остались вопросы, могу подобрать время для осмотра."
    elif "профилактик" in reason or "профгигиен" in reason or analysis.get("needs_hygiene"):
        purpose = "хочу предложить плановый профилактический визит. Вам удобнее записаться сейчас или связаться позже?"
    else:
        purpose = "звоню, чтобы узнать, нужна ли вам консультация стоматолога. Могу помочь подобрать время, если это актуально."

    visit = f"Вы были на приёме {visit_date:%d.%m.%Y}. " if visit_date else ""
    if visit and name:
        visit = visit[0].lower() + visit[1:]
    if visit or not name:
        purpose = purpose[0].upper() + purpose[1:]
    return (
        "«Здравствуйте, это клиника „Ильфа“. Вам удобно говорить?»\n\n"
        "После подтверждения личности пациента:\n"
        f"«{prefix}{visit}{purpose}»"
    )
