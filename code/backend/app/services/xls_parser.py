import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
import xlrd


@dataclass
class ParsedVisitItem:
    service_name: str
    doctor_name: str
    qty: int
    price: float
    line_sum: float
    item_type: str = "service"
    category: str = "Стоматология"


@dataclass
class ParsedVisit:
    visit_id: int
    patient_id: str
    patient_fio: str
    last_name: str
    first_name: str
    middle_name: Optional[str]
    visit_date: date
    author: Optional[str]
    raw_comment: str
    total_sum: float
    is_empty_visit: int
    phone: Optional[str] = None
    gender: Optional[str] = None
    items: List[ParsedVisitItem] = field(default_factory=list)


def normalize_fio(fio: str) -> str:
    """Normalizes patient FIO: lowercase, ё->е, strip extra spaces and special chars."""
    s = (fio or "").strip().lower().replace("ё", "е")
    s = re.sub(r"[^a-zа-я0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def make_patient_id(fio: str) -> str:
    """Stable deterministic 16-char patient_id derived from normalized FIO."""
    norm = normalize_fio(fio)
    if not norm:
        norm = "unknown_patient"
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def split_fio(full_name: str) -> Tuple[str, str, Optional[str]]:
    cleaned = re.sub(r"\s+", " ", (full_name or "").strip())
    parts = [p for p in cleaned.split(" ") if p]
    if len(parts) >= 3:
        return parts[0], parts[1], " ".join(parts[2:])
    if len(parts) == 2:
        return parts[0], parts[1], None
    if len(parts) == 1:
        return parts[0], "—", None
    return "БезФамилии", "Пациент", None


def normalize_doctor_name(name: str) -> str:
    """Normalizes uppercase/mixed-case doctor names (e.g. 'ОСМАНОВ ИЛЬЯС НАРИМАНОВИЧ' -> 'Османов Ильяс Нариманович')."""
    s = re.sub(r"\s+", " ", (name or "").strip())
    if not s:
        return "Врач не указан"
    if s.isupper() or s.islower():
        return " ".join(w.capitalize() for w in s.split(" "))
    return s


def classify_service_category(service_name: str) -> Tuple[str, str]:
    """Classifies dental service/product into (item_type, category)."""
    low = (service_name or "").lower()
    if any(k in low for k in ("паста", "щетк", "ирригатор", "ополаскивател", "гель", "монопуч")):
        return "product", "Товары и уход"
    if any(k in low for k in ("имплант", "straumann", "osstem", "синус", "костн", "мембран", "удален", "абатмент", "формировател", "заглушк", "пин", "швов", "резекц")):
        return "service", "Имплантация и хирургия"
    if any(k in low for k in ("коронк", "винир", "вкладк", "протез", "слепк", "скан", "ортопед", "цементн", "мост", "культ", "временн")):
        return "service", "Ортопедия и коронки"
    if any(k in low for k in ("элайнер", "брекет", "ортодонт", "ретейнер", "капп", "дуга", "пластин")):
        return "service", "Ортодонтия"
    if any(k in low for k in ("гигиен", "чистк", "airflow", "air flow", "ультразвук", "фторирован", "реминерал", "полировк")):
        return "service", "Профгигиена"
    if any(k in low for k in ("эндодонт", "канал", "пульпит", "периодонтит", "распломбир", "гуттаперч")):
        return "service", "Эндодонтия"
    if any(k in low for k in ("кариес", "пломб", "реставрац", "терап", "cofferdam", "коффердам", "optragate")):
        return "service", "Терапия"
    if any(k in low for k in ("томограф", "кт", "снимок", "рентген", "оптг", "прием", "приём", "консультац", "осмотр", "диагност")):
        return "service", "Диагностика и осмотр"
    if any(k in low for k in ("анестез", "аппликацион", "инфильтрацион", "проводников")):
        return "service", "Анестезия"
    return "service", "Прочие услуги"


def _parse_float(val: Any) -> float:
    if val is None or val == "":
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace("\xa0", "").replace(" ", "").replace(",", ".")
    s = re.sub(r"[^\d.\-]", "", s)
    try:
        return float(s) if s else 0.0
    except ValueError:
        return 0.0


def _parse_date_val(val: Any) -> Optional[date]:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val or "").strip()
    if not s:
        return None
    m = re.search(r"(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})", s)
    if m:
        token = m.group(1)
        for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(token, fmt).date()
            except ValueError:
                continue
    return None


def _read_sheet_matrix(filename: str, raw_bytes: bytes) -> List[List[Any]]:
    lower = (filename or "").lower()
    matrix: List[List[Any]] = []

    if lower.endswith(".xls"):
        book = xlrd.open_workbook(file_contents=raw_bytes)
        sheet = book.sheet_by_name("Лист1") if "Лист1" in book.sheet_names() else book.sheet_by_index(0)
        for r in range(sheet.nrows):
            row_vals: List[Any] = []
            for c in range(sheet.ncols):
                cell = sheet.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    dt = xlrd.xldate_as_datetime(cell.value, book.datemode)
                    row_vals.append(dt.date())
                elif cell.ctype == xlrd.XL_CELL_NUMBER and cell.value == int(cell.value):
                    row_vals.append(int(cell.value))
                else:
                    row_vals.append(cell.value)
            matrix.append(row_vals)
    elif lower.endswith(".xlsx"):
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
        ws = wb["Лист1"] if "Лист1" in wb.sheetnames else wb.active
        for row in ws.iter_rows(values_only=True):
            matrix.append(list(row))
    else:
        raise ValueError(f"Неподдерживаемый формат файла: {filename}")

    return matrix


def _is_table_header_row(row: List[Any]) -> Optional[Dict[str, int]]:
    cells = [str(c or "").strip().lower() for c in row]
    mapping: Dict[str, int] = {}

    for idx, text in enumerate(cells):
        if not text:
            continue
        if any(k in text for k in ("наименован", "услуг", "товар", "позиц", "работ")):
            mapping.setdefault("service", idx)
        elif any(k in text for k in ("врач", "исполнител", "специалист", "доктор")):
            mapping.setdefault("doctor", idx)
        elif any(k in text for k in ("кол-во", "колич", "кол.", "qty")):
            mapping.setdefault("qty", idx)
        elif "цена" in text or "price" in text:
            mapping.setdefault("price", idx)
        elif any(k in text for k in ("сумма", "стоимост", "total")):
            mapping.setdefault("sum", idx)
        elif "тип" in text or "категор" in text:
            mapping.setdefault("category", idx)
        elif any(k in text for k in ("пациент", "фио")):
            mapping.setdefault("patient", idx)
        elif any(k in text for k in ("визит", "№")):
            mapping.setdefault("visit_id", idx)
        elif "дата" in text:
            mapping.setdefault("visit_date", idx)
        elif "коммент" in text or "примечан" in text:
            mapping.setdefault("comment", idx)
        elif "телефон" in text or "phone" in text:
            mapping.setdefault("phone", idx)
        elif text in ("пол", "gender"):
            mapping.setdefault("gender", idx)

    if "service" in mapping and any(k in mapping for k in ("sum", "price", "qty", "doctor")):
        return mapping
    return None


def _extract_inline_or_right(row: List[Any], col_idx: int, label_patterns: Tuple[str, ...]) -> str:
    cell_str = str(row[col_idx] or "").strip()
    if ":" in cell_str:
        _, right_part = cell_str.split(":", 1)
        if right_part.strip():
            return right_part.strip()
    else:
        for pat in label_patterns:
            m = re.match(rf"(?i)^{pat}(?:\s+(.+))?$", cell_str)
            if m:
                inline = (m.group(1) or "").strip(" :-–—")
                if inline:
                    return inline
                break
    for j in range(col_idx + 1, len(row)):
        val = row[j]
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return ""


def _parse_visit_card(matrix: List[List[Any]], filename: str) -> Optional[List[ParsedVisit]]:
    """
    Parses real 'Ильфа' clinic visit card layout (Лист1):
      Row 0: № -> 104927
      Row 1: Дата визита -> 25.10.2025
      Row 3: Фамилия -> Фамилия 9
      Row 4: Имя -> Имя 9
      Row 5: Пол -> Муж / Жен / ''
      Row 7: Автор -> ООО ЦСС Ильфа
      Row 8: Комментарий -> ...
      Row 11: Наименование | Врач | Количество | Цена | Сумма
    Also supports single-line 'Пациент:' and 'Визит №' card variants.
    """
    table_row_idx: Optional[int] = None
    table_cols: Optional[Dict[str, int]] = None

    for r_idx, row in enumerate(matrix):
        hdr = _is_table_header_row(row)
        if hdr and "patient" not in hdr:
            table_row_idx = r_idx
            table_cols = hdr
            break

    header_end = table_row_idx if table_row_idx is not None else len(matrix)

    visit_id: Optional[int] = None
    visit_date: Optional[date] = None
    patient_last: str = ""
    patient_first: str = ""
    patient_middle: str = ""
    patient_full_inline: str = ""
    author: Optional[str] = None
    header_doctor: Optional[str] = None
    raw_comment: str = ""
    phone: Optional[str] = None
    gender: Optional[str] = None

    for r_idx in range(header_end):
        row = matrix[r_idx]
        for c_idx, raw_val in enumerate(row):
            cell_str = str(raw_val or "").strip()
            if not cell_str:
                continue
            low = cell_str.lower()

            # 1. Visit ID: exact "№", "Визит №", "Номер визита"
            if (low in ("№", "no", "номер") or ("визит" in low and ("№" in low or "номер" in low or re.search(r"визит\s*\d+", low)))) and visit_id is None:
                val_str = _extract_inline_or_right(row, c_idx, (r"визит\s*№?", r"номер\s*визита", r"№"))
                combined = f"{cell_str} {val_str}"
                m_num = re.search(r"(\d{3,12})", val_str) or re.search(r"(?:визит\s*№?\s*|№\s*)(\d{3,12})", combined, re.IGNORECASE)
                if m_num:
                    visit_id = int(m_num.group(1))
                if visit_date is None:
                    visit_date = _parse_date_val(combined)

            # 2. Visit Date
            elif low.startswith("дата") and visit_date is None:
                val_str = _extract_inline_or_right(row, c_idx, (r"дата\s*визита", r"дата"))
                visit_date = _parse_date_val(val_str or cell_str)

            # 3. Separate Фамилия / Имя / Отчество (Real Ильфа MIS export!)
            elif re.match(r"^фамилия\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"фамилия",))
                if val and not patient_last:
                    patient_last = val
            elif re.match(r"^имя\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"имя",))
                if val and not patient_first:
                    patient_first = val
            elif re.match(r"^отчество\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"отчество",))
                if val and not patient_middle:
                    patient_middle = val

            # 4. Combined "Пациент" (NOT Автор / Врач)
            elif re.match(r"^пациент\b", low) and "автор" not in low and "врач" not in low:
                val = _extract_inline_or_right(row, c_idx, (r"пациент",))
                if val and not patient_full_inline:
                    patient_full_inline = val

            # 5. Author
            elif re.match(r"^автор\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"автор(?:\s*визита)?",))
                if val and not author:
                    author = val

            # 6. Header Doctor
            elif re.match(r"^(?:лечащий\s+)?врач\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"(?:лечащий\s+)?врач",))
                if val and not header_doctor:
                    header_doctor = val

            # 7. Comment (break row loop so words inside comment text are never treated as labels)
            elif re.match(r"^(?:комментарий|примечание)\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"комментарий", r"примечание"))
                if val:
                    raw_comment = val
                break

            # 8. Gender / Phone
            elif re.match(r"^пол\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"пол",))
                if val:
                    gender = val
            elif re.match(r"^(?:телефон|тел\.?)\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"телефон", r"тел\.?"))
                if val:
                    phone = val

    if patient_last or patient_first or patient_middle:
        patient_fio = " ".join(filter(None, [patient_last, patient_first, patient_middle]))
        last_name = patient_last or "БезФамилии"
        first_name = patient_first or "Пациент"
        middle_name = patient_middle or None
    elif patient_full_inline:
        patient_fio = re.sub(r"\s+", " ", patient_full_inline.strip())
        last_name, first_name, middle_name = split_fio(patient_fio)
    else:
        if visit_id is None:
            return None
        patient_fio = "Пациент без имени"
        last_name, first_name, middle_name = "Пациент", "без имени", None

    if visit_date is None:
        visit_date = date.today()

    if visit_id is None:
        m_file = re.search(r"(\d{4,10})", filename)
        visit_id = int(m_file.group(1)) if m_file else int(
            hashlib.sha256(f"{filename}:{patient_fio}:{visit_date}".encode()).hexdigest()[:8], 16
        )

    items: List[ParsedVisitItem] = []
    total_sum = 0.0

    if table_row_idx is not None and table_cols is not None:
        for r_idx in range(table_row_idx + 1, len(matrix)):
            row = matrix[r_idx]
            if not any(v is not None and str(v).strip() != "" for v in row):
                continue

            first_non_empty = next(
                (str(v).strip().lower() for v in row if v is not None and str(v).strip() != ""), ""
            )
            if first_non_empty.startswith(("итого", "всего", "к оплате", "скидка", "оплачено")):
                continue

            srv_idx = table_cols["service"]
            service_name = str(row[srv_idx] or "").strip() if srv_idx < len(row) else ""
            if not service_name or service_name.lower().startswith(("итого", "всего")):
                continue

            doc_idx = table_cols.get("doctor")
            raw_doc = (
                str(row[doc_idx] or "").strip()
                if doc_idx is not None and doc_idx < len(row)
                else ""
            ) or header_doctor or author or "Врач не указан"
            doctor_name = normalize_doctor_name(raw_doc)

            qty_idx = table_cols.get("qty")
            qty = max(1, int(_parse_float(row[qty_idx]) if qty_idx is not None and qty_idx < len(row) else 1) or 1)

            price_idx = table_cols.get("price")
            price = _parse_float(row[price_idx]) if price_idx is not None and price_idx < len(row) else 0.0

            sum_idx = table_cols.get("sum")
            raw_sum_cell = row[sum_idx] if sum_idx is not None and sum_idx < len(row) else None
            has_explicit_sum = raw_sum_cell is not None and str(raw_sum_cell).strip() != ""
            line_sum = _parse_float(raw_sum_cell) if has_explicit_sum else 0.0
            if not has_explicit_sum and price > 0:
                line_sum = round(price * qty, 2)
            if price == 0 and line_sum > 0:
                price = round(line_sum / qty, 2)

            item_type, category = classify_service_category(service_name)
            cat_idx = table_cols.get("category")
            if cat_idx is not None and cat_idx < len(row) and str(row[cat_idx] or "").strip():
                category = str(row[cat_idx]).strip()

            items.append(
                ParsedVisitItem(
                    service_name=service_name,
                    doctor_name=doctor_name,
                    qty=qty,
                    price=round(price, 2),
                    line_sum=round(line_sum, 2),
                    item_type=item_type,
                    category=category,
                )
            )
            total_sum += line_sum

    pid = make_patient_id(patient_fio)

    return [
        ParsedVisit(
            visit_id=visit_id,
            patient_id=pid,
            patient_fio=patient_fio,
            last_name=last_name,
            first_name=first_name,
            middle_name=middle_name,
            visit_date=visit_date,
            author=author or header_doctor,
            raw_comment=raw_comment.strip(),
            total_sum=round(total_sum, 2),
            is_empty_visit=1 if (len(items) == 0 or total_sum == 0) else 0,
            phone=phone,
            gender=gender,
            items=items,
        )
    ]


def _parse_tabular_export(matrix: List[List[Any]], filename: str) -> List[ParsedVisit]:
    """Secondary fallback for flat multi-row Excel tables."""
    header_idx: Optional[int] = None
    cols: Optional[Dict[str, int]] = None
    for r_idx, row in enumerate(matrix[:10]):
        hdr = _is_table_header_row(row)
        if hdr:
            header_idx = r_idx
            cols = hdr
            break

    if header_idx is None or cols is None:
        raise ValueError(f"Не распознана структура карточки визита или таблицы в {filename}")

    grouped: Dict[Tuple[int, str], ParsedVisit] = {}
    for r_idx in range(header_idx + 1, len(matrix)):
        row = matrix[r_idx]
        if not any(v is not None and str(v).strip() != "" for v in row):
            continue

        def get_c(key: str, default: Any = "") -> Any:
            idx = cols.get(key)
            if idx is None or idx >= len(row):
                return default
            return row[idx] if row[idx] is not None else default

        fio = str(get_c("patient", "Пациент без имени")).strip() or "Пациент без имени"
        if fio.lower().startswith(("итого", "всего")):
            continue
        pid = make_patient_id(fio)
        vdate = _parse_date_val(get_c("visit_date", "")) or date.today()
        vid_raw = str(get_c("visit_id", "")).strip()
        m_vid = re.search(r"(\d+)", vid_raw)
        visit_id = int(m_vid.group(1)) if m_vid else int(
            hashlib.sha256(f"{pid}:{vdate}:{filename}".encode()).hexdigest()[:8], 16
        )
        doctor_name = normalize_doctor_name(str(get_c("doctor", "Врач не указан")))
        service_name = str(get_c("service", "")).strip()
        qty = max(1, int(_parse_float(get_c("qty", 1)) or 1))
        price = _parse_float(get_c("price", 0))
        sum_idx = cols.get("sum")
        raw_sum_cell = row[sum_idx] if sum_idx is not None and sum_idx < len(row) else None
        has_explicit_sum = raw_sum_cell is not None and str(raw_sum_cell).strip() != ""
        line_sum = _parse_float(raw_sum_cell) if has_explicit_sum else 0.0
        if not has_explicit_sum and price > 0:
            line_sum = round(price * qty, 2)
        if price == 0 and line_sum > 0:
            price = round(line_sum / qty, 2)
        comment = str(get_c("comment", "")).strip()
        phone = str(get_c("phone", "")).strip() or None
        gender = str(get_c("gender", "")).strip() or None

        key = (visit_id, pid)
        if key not in grouped:
            ln, fn, mn = split_fio(fio)
            grouped[key] = ParsedVisit(
                visit_id=visit_id,
                patient_id=pid,
                patient_fio=re.sub(r"\s+", " ", fio),
                last_name=ln,
                first_name=fn,
                middle_name=mn,
                visit_date=vdate,
                author=doctor_name,
                raw_comment=comment,
                total_sum=0.0,
                is_empty_visit=1,
                phone=phone,
                gender=gender,
                items=[],
            )
        v = grouped[key]
        if comment and not v.raw_comment:
            v.raw_comment = comment
        if service_name:
            item_type, category = classify_service_category(service_name)
            v.items.append(
                ParsedVisitItem(
                    service_name=service_name,
                    doctor_name=doctor_name,
                    qty=qty,
                    price=round(price, 2),
                    line_sum=round(line_sum, 2),
                    item_type=item_type,
                    category=category,
                )
            )
            v.total_sum = round(v.total_sum + line_sum, 2)
            if v.total_sum > 0:
                v.is_empty_visit = 0

    if not grouped:
        raise ValueError(f"В файле {filename} не найдено записей о визитах")
    return list(grouped.values())


def parse_clinic_excel(filename: str, raw_bytes: bytes) -> List[ParsedVisit]:
    """Parses a single 'Ильфа' .xls or .xlsx file into normalized ParsedVisit objects."""
    matrix = _read_sheet_matrix(filename, raw_bytes)
    if not matrix:
        raise ValueError(f"Пустой лист в файле {filename}")

    card_visits = _parse_visit_card(matrix, filename)
    if card_visits is not None:
        return card_visits

    return _parse_tabular_export(matrix, filename)
