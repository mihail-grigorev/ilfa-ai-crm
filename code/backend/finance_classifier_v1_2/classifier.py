import csv
import json
import re

from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

from models import FinancialEvent


# ============================================================
# OPERATION TYPES
# ============================================================

PAYMENT = "PAYMENT"
ADVANCE = "ADVANCE"
DEBT = "DEBT"
REFUND = "REFUND"
INSTALLMENT = "INSTALLMENT"
DISCOUNT = "DISCOUNT"
WRITE_OFF = "WRITE_OFF"
INVOICE = "INVOICE"
AMBIGUOUS = "AMBIGUOUS"


# ============================================================
# STATUSES
# ============================================================

TEXT_STATED_RECEIVED = "TEXT_STATED_RECEIVED"
PLANNED = "PLANNED"
REQUESTED = "REQUESTED"
EXISTING = "EXISTING"
OPEN_CLAIM = "OPEN_CLAIM"
ACTIVE_UNKNOWN = "ACTIVE_UNKNOWN"
APPLIED_TEXT = "APPLIED_TEXT"
ISSUED_TEXT = "ISSUED_TEXT"
REQUIRES_REVIEW = "REQUIRES_REVIEW"


# ============================================================
# AMOUNT EXTRACTION
# ============================================================

NUMBER_PATTERN = (
    r"\d{1,3}(?:[ \u00a0]\d{3})+(?:[,.]\d+)?"
    r"|\d+(?:[,.]\d+)?"
)

MONEY_PATTERN = re.compile(
    rf"""
    (?<![\w/])
    (?P<number>{NUMBER_PATTERN})
    \s*
    (?P<multiplier>
        тыс(?:яч(?:а|и)?)?\.?
        |
        млн(?:\.|ов|а)?
        |
        миллиона?
        |
        миллиард(?:а|ов)?
        |
        к
    )?
    \s*
    (?P<currency>
        руб(?:\.|лей|ля)?
        |
        рублей
        |
        р\.?
        |
        ₽
    )?
    (?![\w/])
    """,
    re.IGNORECASE | re.VERBOSE,
)

DATE_PATTERN = re.compile(
    r"\b\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?\b"
)

TIME_PATTERN = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b")

PHONE_PATTERN = re.compile(
    r"(?<!\w)(?:\+7|8)\s*"
    r"[\s( -]*\d{3}[\s) -]*"
    r"\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\w)"
)

IDENTIFIER_PATTERN = re.compile(
    r"""
    (?:
        пациент
        |
        клиента?
        |
        визит
        |
        карта
        |
        договор
        |
        заказ
        |
        запись
    )
    \s*
    (?:№|номер|no\.?)?
    \s*
    [#№]?
    \s*
    \d+
    """,
    re.IGNORECASE | re.VERBOSE,
)

PERCENT_PATTERN = re.compile(
    rf"(?<!\w)(?:{NUMBER_PATTERN})\s*%",
    re.IGNORECASE,
)

# Context must be immediately before the amount. We intentionally do not
# accept a financial word after an unrelated number (e.g. "удалить 8,
# списали со счета 618402").
MONEY_PREFIX_PATTERN = re.compile(
    r"""
    (?:
        оплат\w*
        |
        платеж\w*
        |
        платёж\w*
        |
        внес\w*
        |
        аванс\w*
        |
        предоплат\w*
        |
        долг\w*
        |
        задолженност\w*
        |
        остаток
        |
        вернуть
        |
        возврат\w*
        |
        доплат\w*
        |
        скидк\w*
        |
        списан\w*
        |
        списать
        |
        счет
        |
        счёт
        |
        сумма
    )
    (?:[^\d]{0,28})$
    """,
    re.IGNORECASE | re.VERBOSE,
)


def normalize_text(text: str) -> str:
    """Normalize whitespace and Russian ё without changing meaning."""
    if not isinstance(text, str):
        return ""

    text = text.replace("\u00a0", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("ё", "е").replace("Ё", "Е")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def parse_amount(
    number: str,
    multiplier: Optional[str] = None,
) -> Decimal:
    """Parse a monetary number without floating-point precision loss."""
    cleaned = number.replace(" ", "").replace("\u00a0", "")
    cleaned = cleaned.replace(",", ".")

    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Некорректная сумма: {number}") from exc

    if multiplier:
        unit = multiplier.lower().rstrip(".")

        if unit.startswith("тыс") or unit == "к":
            value *= Decimal("1000")
        elif unit.startswith("млн") or unit.startswith("миллион"):
            value *= Decimal("1000000")
        elif unit.startswith("миллиард"):
            value *= Decimal("1000000000")

    return value.quantize(Decimal("0.01"))


def _excluded_spans(text: str) -> list[tuple[int, int]]:
    """Return spans that must never be interpreted as money."""
    spans = []

    for pattern in (
        DATE_PATTERN,
        TIME_PATTERN,
        PHONE_PATTERN,
        IDENTIFIER_PATTERN,
        PERCENT_PATTERN,
    ):
        spans.extend(match.span() for match in pattern.finditer(text))

    return spans


def _overlaps(
    start: int,
    end: int,
    spans: list[tuple[int, int]],
) -> bool:
    return any(
        start < excluded_end and end > excluded_start
        for excluded_start, excluded_end in spans
    )


def extract_amounts(text: str) -> list[Decimal]:
    """
    Extract monetary values while excluding dates, times, phones,
    identifiers and percentages.

    Bare numbers are accepted only when a money term occurs immediately
    before them. Currency and explicit multipliers are self-sufficient.
    """
    text = normalize_text(text)

    if not text:
        return []

    excluded = _excluded_spans(text)
    amounts: list[Decimal] = []

    for match in MONEY_PATTERN.finditer(text):
        start, end = match.span()

        if _overlaps(start, end, excluded):
            continue

        number = match.group("number")
        multiplier = match.group("multiplier")
        currency = match.group("currency")

        prefix = text[max(0, start - 45):start]
        has_money_context = bool(
            currency
            or multiplier
            or MONEY_PREFIX_PATTERN.search(prefix)
        )

        if not has_money_context:
            continue

        try:
            amount = parse_amount(number, multiplier)
        except ValueError:
            continue

        if amount > 0:
            amounts.append(amount)

    # If a second bare number follows the first amount after "и" or a comma,
    # preserve the ambiguity instead of silently ignoring it.
    if amounts:
        first_match = next(
            (
                match for match in MONEY_PATTERN.finditer(text)
                if not _overlaps(*match.span(), excluded)
            ),
            None,
        )
        if first_match is not None:
            tail = text[first_match.end():]
            extra = re.search(
                rf"(?:\s+и\s+|,\s*)(?P<number>{NUMBER_PATTERN})(?![\w/])",
                tail,
                re.IGNORECASE,
            )
            if extra:
                extra_start = first_match.end() + extra.start("number")
                extra_end = first_match.end() + extra.end("number")
                if not _overlaps(extra_start, extra_end, excluded):
                    try:
                        extra_value = parse_amount(extra.group("number"))
                    except ValueError:
                        extra_value = Decimal("0")
                    if extra_value > 0:
                        amounts.append(extra_value)

    return amounts


# ============================================================
# COMMENT SPLITTING
# ============================================================

OPERATION_START = (
    r"оплата|оплатить|оплатил|оплатили|оплатит|"
    r"взять оплату|внести оплату|"
    r"аванс|предоплата|долг|задолженность|остаток|"
    r"вернуть|возврат|рассрочка|скидка|"
    r"списать|списание|доплата|доплатить|"
    r"счет|счёт"
)


def split_into_parts(text: str) -> list[str]:
    """
    Split comments on sentence/newline boundaries and on comma/'и'
    immediately before a new financial operation.
    """
    text = normalize_text(text)

    if not text:
        return []

    # New lines are meaningful separators in visit comments.
    blocks = re.split(r"[\n.!?;]+", text)
    result: list[str] = []

    for block in blocks:
        block = block.strip()
        if not block:
            continue

        comma_parts = re.split(
            rf",\s*(?=(?:{OPERATION_START})\b)",
            block,
            flags=re.IGNORECASE,
        )

        for comma_part in comma_parts:
            comma_part = comma_part.strip()
            if not comma_part:
                continue

            conjunction_parts = re.split(
                rf"\s+и\s+(?=(?:{OPERATION_START})\b)",
                comma_part,
                flags=re.IGNORECASE,
            )

            for item in conjunction_parts:
                item = item.strip(" \t/")
                if item:
                    result.append(item)

    return result


# ============================================================
# OPERATION DETECTION
# ============================================================

def detect_operation(text: str) -> list[str]:
    """Detect financial operations, suppressing known contextual false positives."""
    text = normalize_text(text).lower()

    if not text:
        return []

    operations: list[str] = []

    no_payment_context = bool(
        re.search(
            r"\bбез\s+оплат\w*\b"
            r"|\bне\s+прием\b[^.!?;]{0,50}\bоплат\w*\b"
            r"|\bне\s+для\s+выставления\s+оплат\w*\b"
            r"|\bбез\s+выставления\s+оплат\w*\b",
            text,
        )
    )

    # A write-off from an advance is a use of an existing balance,
    # not a new advance and not a new payment.
    advance_writeoff = bool(
        re.search(
            r"\b(?:списать|списали|списано|списание)\b[^.!?;]{0,35}"
            r"\bс\s+аванса\b"
            r"|\bаванс\s+можно\s+списывать\b"
            r"|\bоплат\w*\b[^.!?;]{0,30}\bс\s+аванса\b",
            text,
        )
    ) and not re.search(
        r"\b(?:не\s+списывать|не\s+списать|аванс\s+не\s+трогать)\b",
        text,
    )

    if advance_writeoff:
        operations.append(WRITE_OFF)
    else:
        if re.search(
            r"\b(?:списать|списали|списано|списание)\b|\bаванс\s+можно\s+списывать\b",
            text,
        ):
            operations.append(WRITE_OFF)

    # Refund.
    if re.search(
        r"\b(?:вернуть|возврат|возвращен\w*|вернули)\b",
        text,
    ) and not re.search(
        r"\b(?:не\s+возвращать|не\s+вернуть|возврат\s+не\s+нужен)\b",
        text,
    ):
        operations.append(REFUND)

    # Debt. "Должна оплатить долг" is a debt event, not two events.
    has_debt = bool(
        re.search(
            r"\b(?:долг\w*|задолженност\w*|остаток\s+долга)\b",
            text,
        )
    )
    if has_debt:
        operations.append(DEBT)

    # Advance: do not classify mere references to an advance as a new
    # advance event when the text says to use/avoid an existing advance.
    advance_reference_only = bool(
        re.search(
            r"\b(?:аванс\s+только|аванс\s+не\s+трогать|"
            r"аванс\s+не\s+списывать|с\s+аванса)\b",
            text,
        )
    )

    advance_transaction = bool(
        re.search(
            r"\b(?:аванс(?:а|у|ом|е)?|предоплат(?:а|ы|у|ой|е)?)\b",
            text,
        )
    )

    advance_is_explicit_event = bool(
        re.search(
            r"\b(?:есть\s+аванс|имеется\s+аванс|"
            r"внесение(?:\s+\d[\d\s,.]*)?\s+(?:аванса?|предоплаты?)|"
            r"внести\s+(?:\d[\d\s,.]*(?:к|тыс)?\s+)?(?:аванс|предоплату)|"
            r"внесет\s+\d[\d\s,.]*\s+(?:на\s+)?аванс|"
            r"внесет\s+оплату\s+аванса|"
            r"должна\s+внести\s+(?:\d[\d\s,.]*(?:к|тыс)?\s+)?(?:аванс|предоплату)|"
            r"должен\s+внести\s+(?:\d[\d\s,.]*(?:к|тыс)?\s+)?(?:аванс|предоплату)|"
            r"внесен\w*\s+аванс|внесена\s+предоплата|"
            r"аванс\s+получен|оплата\s+аванса|"
            r"взять\s+аванс|принять\s+аванс|"
            r"для\s+предоплаты)\b",
            text,
        )
        or re.search(r"\bаванс\s+\d", text)
        or re.search(r"\bпредоплат\w*\b", text)
    )

    if (
        advance_transaction
        and advance_is_explicit_event
        and not advance_reference_only
        and not advance_writeoff
    ):
        operations.append(ADVANCE)

    # Installment.
    if re.search(
        r"\bрассрочк(?:а|и|у|ой|е)?\b",
        text,
    ):
        operations.append(INSTALLMENT)

    # Discount. "Оплата со скидкой" is one payment event with a qualifier,
    # not automatically two separate financial operations.
    has_payment_phrase = bool(
        re.search(
            r"\b(?:оплат\w*|платеж\w*|платёж\w*|доплат\w*)\b",
            text,
        )
    )
    discount_is_action = bool(
        re.search(
            r"\b(?:сделать\s+скидк\w*|предоставить\s+скидк\w*|"
            r"скидка\s+применена|предоставлена\s+скидка|"
            r"скидку\s+\d)",
            text,
        )
    )
    discount_is_qualifier = bool(
        re.search(r"\bсо\s+скидк\w*\b", text)
    )

    if re.search(r"\bскидк\w*\b", text):
        if not (has_payment_phrase and discount_is_qualifier and not discount_is_action):
            operations.append(DISCOUNT)

    # Invoice: "со счета" is not an invoice.
    if re.search(
        r"\b(?:выставить\s+счет|выставлен\s+счет|"
        r"счет\s+на\s+оплату|выставить\s+счёт|"
        r"выставлен\s+счёт|счёт\s+на\s+оплату)\b",
        text,
    ):
        operations.append(INVOICE)

    # Payment. Exclude no-charge appointments, administrative notes,
    # debt phrasing and advance transactions already classified above.
    payment_pattern = bool(
        re.search(
            r"\b(?:оплата|оплату|оплаты|оплатить|оплатил|"
            r"оплатила|оплатили|оплатит|оплатят|"
            r"оплачено|оплачена|платеж|платёж|"
            r"взять\s+оплату|внести\s+оплату|"
            r"доплата|доплатить|доплатит|доплатят)\b",
            text,
        )
    )

    payment_is_document_reference = bool(
        re.search(
            r"\b(?:акт|акты|документ\w*)\b[^.!?;]{0,25}\bоб\s+оплате\b"
            r"|\b(?:выставить|выставлен)\s+сч[её]т\b"
            r"|\bсч[её]т\s+на\s+оплату\b",
            text,
        )
    )

    payment_is_debt_phrase = bool(
        has_debt
        and re.search(
            r"\b(?:долж\w*|не\s+оплатил\w*|оплатить)\b[^.!?;]{0,35}"
            r"\b(?:долг\w*|задолженност\w*)\b",
            text,
        )
    )

    payment_is_advance_phrase = bool(
        re.search(
            r"\b(?:оплата\s+аванса|внести\s+оплату\s+аванса|"
            r"внесет\s+оплату\s+аванса)\b",
            text,
        )
    )

    if (
        payment_pattern
        and not no_payment_context
        and not payment_is_document_reference
        and not payment_is_debt_phrase
        and not payment_is_advance_phrase
        and not advance_writeoff
    ):
        operations.append(PAYMENT)

    # Additional payment may be described without the word "оплата".
    # It is treated as PAYMENT, but its status will be conservative.
    if (
        re.search(r"\bдоплат\w*\b", text)
        and PAYMENT not in operations
        and not no_payment_context
    ):
        operations.append(PAYMENT)

    return list(dict.fromkeys(operations))


# ============================================================
# STATUS DETECTION
# ============================================================

def detect_status(
    operation: str,
    text: str,
) -> tuple[str, bool, Optional[str]]:
    """Return status, manual-review flag and review explanation."""
    text = normalize_text(text).lower()

    if operation == REFUND:
        if re.search(
            r"\b(?:вернули|возвращено|возвращен\w*|деньги возвращены)\b",
            text,
        ):
            return (
                TEXT_STATED_RECEIVED,
                True,
                "Возврат заявлен в комментарии; нужна сверка",
            )

        if re.search(
            r"\b(?:не вернули|возврат не выполнен)\b",
            text,
        ):
            return REQUESTED, True, "Возврат не подтвержден"

        return REQUESTED, False, None

    if operation == DEBT:
        return (
            OPEN_CLAIM,
            True,
            "Задолженность указана в тексте; требуется сверка",
        )

    if operation == ADVANCE:
        if re.search(
            r"\b(?:есть аванс|имеется аванс|ранее внесен|ранее внесена)\b",
            text,
        ):
            return EXISTING, False, None

        if re.search(
            r"\b(?:аванс получен|внесен аванс|внесена предоплата|"
            r"оплата аванса|оплачен аванс)\b",
            text,
        ):
            return (
                TEXT_STATED_RECEIVED,
                True,
                "Поступление аванса указано в тексте; нужна сверка",
            )

        if re.search(
            r"\b(?:внести аванс|внести предоплату|должна внести|должен внести|"
            r"внесет оплату аванса|внесет\s+\d+|взять аванс|принять аванс|"
            r"договорились.*внесет)\b",
            text,
        ):
            return PLANNED, False, None

        return (
            REQUIRES_REVIEW,
            True,
            "Неясно, внесен аванс или только запланирован",
        )

    if operation == INSTALLMENT:
        return (
            ACTIVE_UNKNOWN,
            True,
            "Указана рассрочка; условия и остаток требуют проверки",
        )

    if operation == DISCOUNT:
        if re.search(
            r"\b(?:скидка применена|предоставлена скидка|"
            r"со скидкой|скидку предоставили)\b",
            text,
        ):
            return (
                APPLIED_TEXT,
                True,
                "Скидка заявлена в тексте",
            )

        if re.search(
            r"\b(?:сделать скидку|предложить скидку|"
            r"предоставить скидку|нужна скидка)\b",
            text,
        ):
            return PLANNED, True, "Скидка запланирована или предложена"

        return (
            REQUIRES_REVIEW,
            True,
            "Неясно, применена скидка или планируется",
        )

    if operation == WRITE_OFF:
        if re.search(
            r"\b(?:списали|списано|списание выполнено)\b",
            text,
        ):
            return (
                APPLIED_TEXT,
                True,
                "Списание заявлено в тексте",
            )

        if re.search(
            r"\b(?:списать|списание|оплата.*с\s+аванса)\b",
            text,
        ):
            return (
                PLANNED,
                True,
                "Списание указано в комментарии; нужна сверка",
            )

        return (
            REQUIRES_REVIEW,
            True,
            "Требуется уточнить статус списания",
        )

    if operation == INVOICE:
        if re.search(
            r"\b(?:выставлен\s+счет|выставлен\s+счёт)\b",
            text,
        ):
            return (
                ISSUED_TEXT,
                True,
                "Выставление счета указано в тексте",
            )

        return (
            REQUIRES_REVIEW,
            True,
            "Неясен статус счета",
        )

    if operation == PAYMENT:
        if re.search(
            r"\b(?:оплата получена|оплачено|оплачена|"
            r"оплатил|оплатила|оплатили|поступила оплата|"
            r"деньги внесены)\b",
            text,
        ):
            return (
                TEXT_STATED_RECEIVED,
                True,
                "Оплата указана в комментарии; "
                "нет подтверждения банка или кассы",
            )

        if re.search(
            r"\b(?:взять оплату|необходимо оплатить|"
            r"нужно оплатить|надо оплатить|ожидается оплата|"
            r"внести оплату|внесет оплату|оплатит|"
            r"доплата до|сказать о доплате|сообщить о доплате|"
            r"должны оплатить|предложить оплатить)\b",
            text,
        ):
            return PLANNED, False, None

        return (
            REQUIRES_REVIEW,
            True,
            "Статус оплаты или доплаты неясен",
        )

    return (
        REQUIRES_REVIEW,
        True,
        "Неизвестный статус операции",
    )


# ============================================================
# CLASSIFICATION
# ============================================================

def classify_all(
    text: str,
    *,
    source_file: Optional[str] = None,
    visit_id: Optional[str] = None,
    sheet_name: Optional[str] = None,
    cell: Optional[str] = None,
) -> list[FinancialEvent]:
    """Classify every identifiable financial event in a comment."""
    text = normalize_text(text)

    if not text:
        return []

    events: list[FinancialEvent] = []

    for part in split_into_parts(text):
        operations = detect_operation(part)

        if not operations:
            continue

        amounts = extract_amounts(part)

        if len(operations) > 1:
            for operation in operations:
                events.append(
                    FinancialEvent(
                        operation_type=operation,
                        status=REQUIRES_REVIEW,
                        amount=None,
                        source_text=part,
                        confidence=0.40,
                        manual_review=True,
                        source_file=source_file,
                        visit_id=visit_id,
                        sheet_name=sheet_name,
                        cell=cell,
                        matched_rule="MULTIPLE_OPERATIONS",
                        review_reason=(
                            "В одном фрагменте обнаружено несколько типов операций"
                        ),
                    )
                )
            continue

        operation = operations[0]
        status, review, reason = detect_status(operation, part)

        amount = amounts[0] if len(amounts) == 1 else None

        if len(amounts) > 1:
            status = REQUIRES_REVIEW
            review = True
            reason = "В одном фрагменте найдено несколько сумм; нужна проверка"
        elif not amounts:
            review = True
            reason = reason or "Сумма не найдена или не распознана"

        confidence = 0.90 if not review else 0.60
        if len(amounts) > 1 or len(operations) > 1:
            confidence = 0.40

        events.append(
            FinancialEvent(
                operation_type=operation,
                status=status,
                amount=amount,
                source_text=part,
                confidence=confidence,
                manual_review=review,
                source_file=source_file,
                visit_id=visit_id,
                sheet_name=sheet_name,
                cell=cell,
                matched_rule=operation,
                review_reason=reason,
            )
        )

    return events


def classify(text: str) -> FinancialEvent:
    """Compatibility wrapper: return one event or AMBIGUOUS."""
    events = classify_all(text)

    if len(events) == 1:
        return events[0]

    return FinancialEvent(
        operation_type=AMBIGUOUS,
        status=REQUIRES_REVIEW,
        amount=None,
        source_text=normalize_text(text),
        confidence=0.0,
        manual_review=True,
        matched_rule="AMBIGUOUS",
        review_reason=(
            "Найдено несколько событий или не удалось определить операцию"
        ),
    )


# ============================================================
# EXPORT
# ============================================================

def export_json(
    events: list[FinancialEvent],
    path: str | Path,
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            [event.to_dict() for event in events],
            file,
            ensure_ascii=False,
            indent=4,
        )


def export_csv(
    events: list[FinancialEvent],
    path: str | Path,
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if not events:
        return

    fieldnames = list(events[0].to_dict().keys())

    with path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for event in events:
            writer.writerow(event.to_dict())
