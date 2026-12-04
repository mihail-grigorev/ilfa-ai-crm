import json
import logging
import re
from datetime import date, timedelta
from typing import Any, Dict, Optional, Tuple

import httpx

from app.config import settings

logger = logging.getLogger("ilfa.llm")

MONTH_MAP = {
    "январ": 1,
    "феврал": 2,
    "март": 3,
    "апрел": 4,
    "ма[йяею]": 5,
    "июн": 6,
    "июл": 7,
    "август": 8,
    "сентябр": 9,
    "октябр": 10,
    "ноябр": 11,
    "декабр": 12,
}

SYSTEM_PROMPT = (
    "Ты аналитик, который готовит персональные предложения для пациентов сети стоматологических клиник «Ильфа». "
    "Пиши персональные предложения как искреннюю заботу, а не рекламу. "
    "На вход подаётся строго обезличенный контекст (152-ФЗ, без ФИО и телефонов). "
    "В скрипте звонка назови подходящего специалиста, повод и цель приёма по истории пациента. "
    "Предложи записаться. Исключи этап подтверждения личности, выдуманные диагнозы и назначения. "
    "Верни ТОЛЬКО валидный JSON:\n"
    "{\n"
    '  "do_not_disturb_until": "YYYY-MM-DD или null",\n'
    '  "needs_hygiene": boolean,\n'
    '  "unfinished_treatment": boolean,\n'
    '  "financial_balance": number,\n'
    '  "inferred_context": "краткое резюме флагов на русском",\n'
    '  "should_create_offer": boolean,\n'
    '  "trigger_reason": "краткая причина триггера",\n'
    '  "offer_text": "персональный текст заботы на русском без выдуманных имён",\n'
    '  "call_script": "мягкий заботливый скрипт звонка оператору",\n'
    '  "recommended_action": "call или message — кому лучше позвонить, а кому написать в мессенджер",\n'
    '  "priority": "high | medium | normal",\n'
    '  "ai_rationale": "краткая ИИ-рекомендация оператору: что и кому сделать и почему (1-2 предложения)",\n'
    '  "estimated_revenue": number\n'
    "}"
)


def _extract_dnd_until(text_lower: str, today: date) -> Optional[date]:
    dnd_triggers = ("не беспокоить", "не звонить", "не писать", "в отъезде", "командировк", "отлож")
    if not any(t in text_lower for t in dnd_triggers):
        return None

    for prefix, month_num in MONTH_MAP.items():
        if re.search(rf"\b(?:до|по)\s+{prefix}[а-я]*\b", text_lower):
            year = today.year if month_num > today.month else today.year + 1
            return date(year, month_num, 1)

    for prefix, month_num in MONTH_MAP.items():
        if re.search(rf"\b{prefix}[а-я]*\b", text_lower):
            year = today.year if month_num > today.month else today.year + 1
            return date(year, month_num, 1)

    return today + timedelta(days=90)


def _extract_balance(text: str) -> float:
    m = re.search(r"(?:остаток|долг|баланс|списать|доплат[а-я]*)\D{0,15}(\d[\d\s]{1,8})", text, re.IGNORECASE)
    if m:
        digits = re.sub(r"\s+", "", m.group(1))
        try:
            return float(digits)
        except ValueError:
            return 0.0
    return 0.0


def _normalize_llm_payload(parsed: Dict[str, Any], provider_label: str) -> Dict[str, Any]:
    raw_action = str(parsed.get("recommended_action") or "").strip().lower()
    recommended_action = "call" if raw_action == "call" else "message"
    raw_prio = str(parsed.get("priority") or "").strip().lower()
    priority = raw_prio if raw_prio in ("high", "medium", "normal") else "medium"
    return {
        "llm_provider": provider_label,
        "do_not_disturb_until": parsed.get("do_not_disturb_until") or None,
        "needs_hygiene": bool(parsed.get("needs_hygiene", False)),
        "unfinished_treatment": bool(parsed.get("unfinished_treatment", False)),
        "financial_balance": float(parsed.get("financial_balance") or 0.0),
        "inferred_context": str(parsed.get("inferred_context") or "AI-анализ комментария")[:500],
        "should_create_offer": bool(parsed.get("should_create_offer", False)),
        "trigger_reason": str(parsed.get("trigger_reason") or parsed.get("inferred_context") or "AI-анализ")[:255],
        "offer_text": str(parsed.get("offer_text") or ""),
        "call_script": str(parsed.get("call_script") or parsed.get("offer_text") or ""),
        "recommended_action": recommended_action,
        "priority": priority,
        "ai_rationale": str(parsed.get("ai_rationale") or parsed.get("inferred_context") or "Персональная рекомендация по истории визитов")[:500],
        "estimated_revenue": float(parsed.get("estimated_revenue") or 0.0),
    }


def rule_based_analyze(
    raw_comment: str,
    ltv_total: float,
    days_since_last_visit: int,
    has_implant: bool = False,
    hygiene_only: bool = False,
    total_visits: int = 1,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    today = today or date.today()
    text_lower = (raw_comment or "").lower()

    dnd_until = _extract_dnd_until(text_lower, today)
    balance = _extract_balance(raw_comment or "")
    unfinished = any(
        kw in text_lower
        for kw in (
            "ждем работу",
            "ждём работу",
            "коронк",
            "скан",
            "слепк",
            "прод леч",
            "продолж леч",
            "незавершен",
            "временн",
            "элайнер",
            "артикон",
            "в клинике",
            "заказ в клинике",
        )
    )
    needs_hygiene = (
        any(kw in text_lower for kw in ("гигиен", "чистк", "профгигиен", "налет", "налёт"))
        or days_since_last_visit >= 180
    )

    if dnd_until:
        return {
            "llm_provider": "offline-rules",
            "do_not_disturb_until": dnd_until.isoformat(),
            "needs_hygiene": False,
            "unfinished_treatment": unfinished,
            "financial_balance": balance,
            "inferred_context": f"Блокировка контакта (DND) до {dnd_until.strftime('%d.%m.%Y')} по комментарию",
            "should_create_offer": False,
            "trigger_reason": "Активный флаг Do Not Disturb",
            "offer_text": "",
            "call_script": "",
            "recommended_action": "message",
            "priority": "normal",
            "ai_rationale": f"Не беспокоить до {dnd_until.strftime('%d.%m.%Y')} — зафиксировано в комментарии врача.",
            "estimated_revenue": 0.0,
        }

    if unfinished:
        bal_note = f" (остаток к списанию {balance:.0f} руб.)" if balance > 0 else ""
        est_rev = max(balance, 28000.0) if ("коронк" in text_lower or "элайнер" in text_lower) else max(balance, 15000.0)
        return {
            "llm_provider": "offline-rules",
            "do_not_disturb_until": None,
            "needs_hygiene": needs_hygiene,
            "unfinished_treatment": True,
            "financial_balance": balance,
            "inferred_context": f"Незавершённое лечение{bal_note}",
            "should_create_offer": True,
            "trigger_reason": f"Незавершённое лечение{bal_note}",
            "offer_text": (
                "Здравствуйте! Заботимся о вашем комфорте: в клинике «Ильфа» всё готово для продолжения вашего лечения. "
                f"{f'На вашем балансе сохранён остаток {balance:.0f} руб., который можно зачесть при визите. ' if balance > 0 else ''}"
                "Чтобы не прерывать этап и сохранить результат, подберём спокойное удобное окно к вашему доктору?"
            ),
            "call_script": (
                "Добрый день! Это координатор заботы клиники «Ильфа». "
                "Проверяем, как вы себя чувствуете после прошлого этапа лечения — у нас всё готово для продолжения работы. "
                f"{f'Также напоминаем об остатке {balance:.0f} руб. на вашем счёте. ' if balance > 0 else ''}"
                "Когда вам будет комфортно заглянуть к лечащему врачу?"
            ),
            "recommended_action": "call",
            "priority": "high",
            "ai_rationale": f"Позвонить в первую очередь: незавершённый этап лечения{bal_note}. Личный звонок возвращает до 70% таких пациентов.",
            "estimated_revenue": est_rev,
        }

    if has_implant and days_since_last_visit >= 180:
        is_vip_implant = ltv_total >= 150000
        return {
            "llm_provider": "offline-rules",
            "do_not_disturb_until": None,
            "needs_hygiene": True,
            "unfinished_treatment": False,
            "financial_balance": balance,
            "inferred_context": "Установлен имплантат: ежегодный контроль и бережная гигиена",
            "should_create_offer": True,
            "trigger_reason": "Имплантат в истории: контроль и гигиена",
            "offer_text": (
                "Здравствуйте! После установки имплантата особенно важен бережный профилактический уход и контроль приживления. "
                "Приглашаем вас на деликатную гигиену и бесплатный контрольный осмотр к вашему хирургу — чтобы имплантат служил надёжно долгие годы."
            ),
            "call_script": (
                "Добрый день! Клиника «Ильфа». Напоминаем с заботой: после имплантации важно раз в год (или полгода) проводить щадящую профгигиену "
                "вокруг коронок и контрольный осмотр для сохранения гарантии и надёжности. Подсказать удобное время?"
            ),
            "recommended_action": "call" if is_vip_implant else "message",
            "priority": "high" if is_vip_implant else "medium",
            "ai_rationale": (
                "Позвонить: VIP-пациент с имплантатом (> 180 дн. без контроля) — персональное приглашение к хирургу."
                if is_vip_implant
                else "Написать в мессенджер: после имплантации прошло более 6 месяцев, мягкое напоминание о контроле и гигиене."
            ),
            "estimated_revenue": 11500.0,
        }

    if hygiene_only and days_since_last_visit >= 90:
        return {
            "llm_provider": "offline-rules",
            "do_not_disturb_until": None,
            "needs_hygiene": True,
            "unfinished_treatment": False,
            "financial_balance": balance,
            "inferred_context": "В истории только профгигиена: мягкое приглашение проверить скрытый кариес",
            "should_create_offer": True,
            "trigger_reason": "Только гигиена: диагностика кариеса",
            "offer_text": (
                "Здравствуйте! Рады, что вы уделяете внимание профессиональной гигиене в «Ильфе». "
                "Хотим мягко напомнить: профилактический осмотр на скрытый кариес без боли помогает обойтись без сложного лечения. "
                "Приглашаем на бережный чекап в удобное время."
            ),
            "call_script": (
                "Добрый день! Это клиника «Ильфа». Вы проходили у нас профгигиену — хотим с заботой предложить короткий профилактический осмотр "
                "терапевта на скрытый кариес. Процедура проходит максимально бережно и безболезненно. Подберём окно?"
            ),
            "recommended_action": "message",
            "priority": "normal",
            "ai_rationale": "Написать в мессенджер: в истории только профгигиена — ненавязчиво предложить диагностику скрытого кариеса.",
            "estimated_revenue": 8500.0,
        }

    if total_visits == 1 and days_since_last_visit >= 90:
        return {
            "llm_provider": "offline-rules",
            "do_not_disturb_until": None,
            "needs_hygiene": True,
            "unfinished_treatment": False,
            "financial_balance": balance,
            "inferred_context": "Первичный визит без возврата (> 90 дней): заботливый check-in",
            "should_create_offer": True,
            "trigger_reason": "Пришёл 1 раз и пропал (> 90 дн.)",
            "offer_text": (
                "Здравствуйте! Вы были на приёме в клинике «Ильфа» несколько месяцев назад. "
                "Надеемся, всё прошло комфортно! Будем рады пригласить вас на плановый бережный осмотр и профгигиену в удобный день."
            ),
            "call_script": (
                "Добрый день! Это служба заботы клиники «Ильфа». Вы были у нас на приёме несколько месяцев назад — всё ли у вас хорошо? "
                "Предлагаем комфортный контрольный осмотр в удобное для вас время."
            ),
            "recommended_action": "message",
            "priority": "normal",
            "ai_rationale": "Написать в мессенджер: пациент был 1 раз и пропал более 90 дней назад — мягкий check-in без давления.",
            "estimated_revenue": 7500.0,
        }

    if ltv_total >= 150000 or needs_hygiene:
        is_vip = ltv_total >= 150000
        reason = "VIP-пациент: персональное приглашение на профилактику" if is_vip else "Плановая профгигиена (рекомендация / > 6 мес.)"
        return {
            "llm_provider": "offline-rules",
            "do_not_disturb_until": None,
            "needs_hygiene": True,
            "unfinished_treatment": False,
            "financial_balance": balance,
            "inferred_context": reason,
            "should_create_offer": True,
            "trigger_reason": reason,
            "offer_text": (
                "Здравствуйте! С заботой напоминаем о плановой профилактической гигиене в клинике «Ильфа» — "
                "она помогает надолго сохранить результат лечения и здоровье дёсен. Для вас доступны приоритетные окна записи."
            ),
            "call_script": (
                "Добрый день! Персональный координатор клиники «Ильфа». "
                "Доктор рекомендует плановую бережную гигиену и контрольный осмотр. Подсказать приоритетные слоты на этой неделе?"
            ),
            "recommended_action": "call" if is_vip else "message",
            "priority": "high" if is_vip else "normal",
            "ai_rationale": (
                "Позвонить: VIP-пациент (LTV ≥ 150 000 ₽) — предложить приоритетные слоты лично."
                if is_vip
                else "Написать в мессенджер: подошёл срок плановой профгигиены (> 6 мес. или пометка врача)."
            ),
            "estimated_revenue": 12000.0 if is_vip else 7500.0,
        }

    return {
        "llm_provider": "offline-rules",
        "do_not_disturb_until": None,
        "needs_hygiene": False,
        "unfinished_treatment": False,
        "financial_balance": balance,
        "inferred_context": "Визит проанализирован, активных триггеров возврата не выявлено",
        "should_create_offer": False,
        "trigger_reason": "Триггер не требуется",
        "offer_text": "",
        "call_script": "",
        "recommended_action": "message",
        "priority": "normal",
        "ai_rationale": "Активных триггеров возврата не выявлено.",
        "estimated_revenue": 0.0,
    }


def _call_ollama(anonymized_prompt: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    url = f"{settings.ollama_url}/api/chat"
    payload = {
        "model": settings.OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": anonymized_prompt},
        ],
        "stream": False,
        "format": "json",
    }
    try:
        with httpx.Client(timeout=settings.OLLAMA_TIMEOUT_SECONDS) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 404:
                err = f"Ollama model '{settings.OLLAMA_MODEL}' not found (404)"
                logger.warning(err)
                return None, err
            if resp.status_code != 200:
                err = f"Ollama HTTP {resp.status_code}: {resp.text[:200]}"
                logger.warning(err)
                return None, err
            body = resp.json()
            content = body.get("message", {}).get("content", "") or body.get("response", "")
            parsed = json.loads(content)
            if isinstance(parsed, dict):
                return _normalize_llm_payload(parsed, f"ollama:{settings.OLLAMA_MODEL}"), None
            return None, "Ollama returned non-object JSON"
    except httpx.ConnectError as exc:
        err = f"Ollama connection refused ({settings.ollama_url}): {exc}"
        logger.warning(err)
        return None, err
    except httpx.TimeoutException:
        err = f"Ollama timeout after {settings.OLLAMA_TIMEOUT_SECONDS}s"
        logger.warning(err)
        return None, err
    except json.JSONDecodeError as exc:
        err = f"Ollama invalid JSON response: {exc}"
        logger.warning(err)
        return None, err
    except Exception as exc:
        err = f"Ollama error: {exc}"
        logger.warning(err)
        return None, err


def _call_fallback_api(anonymized_prompt: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    api_key = (settings.FALLBACK_API_KEY or "").strip()
    if not api_key:
        return None, "FALLBACK_API_KEY not configured"

    provider = (settings.FALLBACK_LLM_PROVIDER or "gemini").strip().lower()
    model = (settings.FALLBACK_MODEL or "gemini-2.5-flash").strip()

    try:
        with httpx.Client(timeout=25.0) as client:
            if provider == "gemini":
                url = (
                    settings.FALLBACK_API_URL.strip()
                    or f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                )
                payload = {
                    "contents": [
                        {
                            "parts": [
                                {"text": f"{SYSTEM_PROMPT}\n\n{anonymized_prompt}"}
                            ]
                        }
                    ],
                    "generationConfig": {"responseMimeType": "application/json"},
                }
                resp = client.post(url, json=payload)
                if resp.status_code != 200:
                    err = f"Gemini API HTTP {resp.status_code}: {resp.text[:200]}"
                    logger.warning(err)
                    return None, err
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text)
                return _normalize_llm_payload(parsed, f"api-fallback:gemini/{model}"), None

            else:
                url = (
                    settings.FALLBACK_API_URL.strip()
                    or "https://api.openai.com/v1/chat/completions"
                )
                payload = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": anonymized_prompt},
                    ],
                    "response_format": {"type": "json_object"},
                }
                resp = client.post(
                    url,
                    headers={"Authorization": f"Bearer {api_key}"},
                    json=payload,
                )
                if resp.status_code != 200:
                    err = f"OpenAI-compatible API HTTP {resp.status_code}: {resp.text[:200]}"
                    logger.warning(err)
                    return None, err
                data = resp.json()
                text = data["choices"][0]["message"]["content"]
                parsed = json.loads(text)
                return _normalize_llm_payload(parsed, f"api-fallback:{provider}/{model}"), None
    except Exception as exc:
        err = f"Fallback API error ({provider}): {exc}"
        logger.warning(err)
        return None, err


def analyze_visit_with_llm(
    anonymized_prompt: str,
    raw_comment: str,
    ltv_total: float,
    days_since_last_visit: int,
    has_implant: bool = False,
    hygiene_only: bool = False,
    total_visits: int = 1,
    allow_remote_llm: bool = True,
) -> Dict[str, Any]:
    """
    3-tier fault-tolerant AI contour (152-FZ strictly anonymized input):
      Tier 1: Local Ollama (/api/chat)
      Tier 2: External API Fallback (Gemini / OpenAI-compatible)
      Tier 3: Emergency Rule-Based parser
    """
    if allow_remote_llm:
        ollama_res, ollama_err = _call_ollama(anonymized_prompt)
        if ollama_res is not None:
            return ollama_res

        fallback_res, _ = _call_fallback_api(anonymized_prompt)
        if fallback_res is not None:
            return fallback_res
        if ollama_err:
            logger.info("Using offline-rules fallback (%s)", ollama_err)

    return rule_based_analyze(
        raw_comment=raw_comment,
        ltv_total=ltv_total,
        days_since_last_visit=days_since_last_visit,
        has_implant=has_implant,
        hygiene_only=hygiene_only,
        total_visits=total_visits,
    )


def get_llm_status() -> Dict[str, Any]:
    """Probes Ollama /api/tags and checks fallback API configuration for UI indicator."""
    ollama_reachable = False
    ollama_error: Optional[str] = None

    try:
        with httpx.Client(timeout=2.0) as client:
            resp = client.get(f"{settings.ollama_url}/api/tags")
            if resp.status_code == 200:
                models = resp.json().get("models", [])
                available_models = [m.get("name", "") for m in models if m.get("name")]
                if any(
                    m == settings.OLLAMA_MODEL or m.startswith(f"{settings.OLLAMA_MODEL}:") or settings.OLLAMA_MODEL.split(":")[0] in m
                    for m in available_models
                ) or available_models:
                    ollama_reachable = True
                else:
                    ollama_error = f"Ollama online, but no models installed (expected {settings.OLLAMA_MODEL})"
            else:
                ollama_error = f"Ollama /api/tags HTTP {resp.status_code}"
    except httpx.ConnectError:
        ollama_error = f"Connection refused ({settings.ollama_url})"
    except httpx.TimeoutException:
        ollama_error = f"Timeout ({settings.ollama_url})"
    except Exception as exc:
        ollama_error = str(exc)

    fallback_configured = bool((settings.FALLBACK_API_KEY or "").strip())

    if ollama_reachable:
        return {
            "active_provider": "ollama",
            "label": "Ollama OK",
            "model": settings.OLLAMA_MODEL,
            "ollama_reachable": True,
            "ollama_error": None,
            "fallback_configured": fallback_configured,
            "fallback_provider": settings.FALLBACK_LLM_PROVIDER,
            "fallback_model": settings.FALLBACK_MODEL,
        }
    if fallback_configured:
        return {
            "active_provider": "api_fallback",
            "label": "API Fallback",
            "model": f"{settings.FALLBACK_LLM_PROVIDER}/{settings.FALLBACK_MODEL}",
            "ollama_reachable": False,
            "ollama_error": ollama_error,
            "fallback_configured": True,
            "fallback_provider": settings.FALLBACK_LLM_PROVIDER,
            "fallback_model": settings.FALLBACK_MODEL,
        }
    return {
        "active_provider": "offline_rules",
        "label": "Offline Rules",
        "model": "rule-based-152fz",
        "ollama_reachable": False,
        "ollama_error": ollama_error,
        "fallback_configured": False,
        "fallback_provider": settings.FALLBACK_LLM_PROVIDER,
        "fallback_model": settings.FALLBACK_MODEL,
    }
