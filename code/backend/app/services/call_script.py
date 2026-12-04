from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any


FOLLOW_UP = {
    "Эндодонтия": ("стоматологу-терапевту", "проверить состояние зуба после лечения каналов"),
    "Терапия": ("стоматологу-терапевту", "проверить состояние зуба после лечения"),
    "Имплантация и хирургия": ("стоматологу-хирургу", "проверить, как проходит восстановление после вмешательства"),
    "Ортодонтия": ("ортодонту", "оценить ход исправления прикуса"),
    "Ортопедия и коронки": ("стоматологу-ортопеду", "проверить состояние ортопедической конструкции и комфорт при жевании"),
}


def build_call_script(
    analysis: Mapping[str, Any],
    *,
    first_name: str,
    visit_date: date | None,
    services: Iterable[tuple[str, str]],
) -> str:
    """Use known visit details locally when the generated script is missing or templated."""
    generated = str(analysis.get("call_script") or "").strip()
    if generated and analysis.get("llm_provider") != "offline-rules":
        return generated

    reason = str(analysis.get("trigger_reason") or "").casefold()
    visit_services = list(services)
    categories = {category for _, category in visit_services}
    specialties = categories.intersection(FOLLOW_UP)
    specialty = next(iter(specialties)) if len(specialties) == 1 else None
    names = " ".join(name.casefold() for name, category in visit_services if category == specialty)

    unfinished = analysis.get("unfinished_treatment") or "незаверш" in reason
    if "имплант" in reason and not unfinished:
        purpose = (
            "Предлагаю записаться на контроль к стоматологу-хирургу. "
            "На приёме врач проверит состояние имплантата и тканей вокруг него."
        )
    elif "только гигиена" in reason and not unfinished:
        purpose = (
            "Предлагаю записаться к стоматологу-терапевту на профилактический осмотр после профгигиены. "
            "Врач проверит состояние зубов и дёсен."
        )
    elif specialty:
        doctor, goal = FOLLOW_UP[specialty]
        if specialty == "Ортодонтия":
            if "брекет" in names and "элайнер" not in names:
                goal = "проверить состояние брекетов и обсудить следующий этап лечения"
            elif "элайнер" in names and "брекет" not in names:
                goal = "проверить, как прилегают элайнеры, и уточнить график их смены"
        elif specialty == "Ортопедия и коронки" and "коронк" in names:
            goal = "проверить состояние коронки и комфорт при жевании"
        if unfinished:
            purpose = f"Предлагаю записаться к {doctor}, чтобы {goal}. Врач уточнит, какой этап лечения запланирован дальше."
        else:
            purpose = f"Предлагаю записаться на контрольный приём к {doctor}, чтобы {goal}."
    elif unfinished:
        purpose = (
            "Предлагаю контрольный приём у лечащего стоматолога. "
            "Врач оценит результат предыдущего этапа и уточнит план продолжения лечения."
        )
    elif "пришёл 1 раз" in reason:
        purpose = (
            "Звоню узнать, остались ли у вас вопросы после первого приёма. "
            "Могу записать вас к стоматологу на повторный осмотр, чтобы уточнить план лечения."
        )
    elif "профилактик" in reason or "профгигиен" in reason or analysis.get("needs_hygiene"):
        purpose = "Предлагаю профилактический осмотр у стоматолога-терапевта, чтобы проверить состояние зубов, дёсен и необходимость профгигиены."
    else:
        purpose = (
            "Предлагаю повторный осмотр у стоматолога, чтобы обсудить вопросы после прошлого приёма "
            "и уточнить, нужен ли следующий визит по плану лечения."
        )

    name = first_name.strip()
    greeting = f"{name}, здравствуйте" if name else "Здравствуйте"
    visit = f"Звоню по поводу вашего приёма {visit_date:%d.%m.%Y}. " if visit_date else ""
    return (
        f"«{greeting}! Это клиника „Ильфа“. Вам удобно говорить?»\n\n"
        f"«{visit}{purpose} Подобрать удобное время?»"
    )
