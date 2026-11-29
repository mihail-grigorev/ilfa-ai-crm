import csv
import hashlib
from html.parser import HTMLParser
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple
import zipfile

import openpyxl
import xlrd

from app.services.pii_guard import pseudonymize_patient_id


@dataclass
class ParsedVisitItem:
    service_name: str
    doctor_name: str
    qty: float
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


@dataclass
class ParseQualityReport:
    visits: List[ParsedVisit] = field(default_factory=list)
    valid_rows: int = 0
    skipped_missing_date: int = 0
    empty_doctor_count: int = 0
    fractional_qty_count: int = 0


def normalize_fio(fio: str) -> str:
    """Normalizes patient FIO: lowercase, ё->е, strip extra spaces and special chars."""
    s = (fio or "").strip().lower().replace("ё", "е")
    s = re.sub(r"[^a-zа-я0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def make_patient_id(fio: str) -> str:
    """Stable deterministic 16-char HMAC-SHA256 patient_id derived from normalized FIO."""
    return pseudonymize_patient_id(normalize_fio(fio))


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
    """Normalizes uppercase/mixed-case doctor names."""
    s = re.sub(r"\s+", " ", (name or "").strip())
    if not s:
        return "Не указан"
    if s.isupper() or s.islower():
        return " ".join(w.capitalize() for w in s.split(" "))
    return s


# Prioritized regex rules with word boundaries and exclusions
_CLASSIFIER_RULES: List[Tuple[str, str, Tuple[str, ...], Tuple[str, ...]]] = [
    (
        "product",
        "Товары и уход",
        (r"\bпаст\w*", r"\bщ[её]тк\w*", r"\bирригатор\w*", r"\bополаскивател\w*", r"\bгел[ья]\w*", r"\bмонопуч\w*"),
        (),
    ),
    (
        "service",
        "Профгигиена",
        (
            r"\bгигиен\w*",
            r"\bчистк\w*",
            r"\bair\s*flow\b",
            r"\bультразвук\w*",
            r"\bфторирован\w*",
            r"\bреминерал\w*",
            r"\bполировк\w*",
            r"\b(?:удалени[ея]|сняти[ея])\s+(?:зубн\w*\s+)?отложен\w*",
            r"\bзубн\w*\s+камн\w*",
        ),
        (),
    ),
    (
        "service",
        "Анестезия",
        (
            r"\bанестез\w*",
            r"\bаппликацион\w*",
            r"\bинфильтрацион\w*",
            r"\bпроводников\w*",
            r"\bэпинефрин\w*",
            r"\bартикаин\w*",
            r"\bубистезин\w*",
            r"\bскандонест\w*",
            r"\bлидокаин\w*",
            r"\bмепивакаин\w*",
        ),
        (),
    ),
    (
        "service",
        "Эндодонтия",
        (
            r"\bэндодонт\w*",
            r"\bканал\w*",
            r"\bпульпит\w*",
            r"\bпериодонтит\w*",
            r"\bраспломбир\w*",
            r"\bгуттаперч\w*",
        ),
        (),
    ),
    (
        "service",
        "Терапия",
        (
            r"\bкариес\w*",
            r"\bпломб\w*",
            r"\bреставрац\w*",
            r"\bтерап\w*",
            r"\bcofferdam\b",
            r"\bкоффердам\w*",
            r"\boptragate\b",
        ),
        (),
    ),
    (
        "service",
        "Имплантация и хирургия",
        (
            r"\bимплант\w*",
            r"\bstraumann\b",
            r"\bosstem\b",
            r"\bсинус\w*",
            r"\bкостн\w*",
            r"\bмембран\w*",
            r"\bабатмент\w*",
            r"\bформировател\w*",
            r"\bзаглушк\w*",
            r"\bрезекц\w*",
            r"\bналожени[ея]\s+швов\b",
            r"\bудалени[ея]\s+(?:зуб\w*|корн\w*|кист\w*)",
        ),
        (r"\bотложен\w*",),
    ),
    (
        "service",
        "Ортодонтия",
        (r"\bэлайнер\w*", r"\bбрекет\w*", r"\bортодонт\w*", r"\bретейнер\w*", r"\bкапп\w*", r"\bдуг[аи]\b", r"\bпластин\w*"),
        (),
    ),
    (
        "service",
        "Ортопедия и коронки",
        (
            r"\bкоронк\w*",
            r"\bвинир\w*",
            r"\bвкладк\w*",
            r"\bпротез\w*",
            r"\bслепк\w*",
            r"\bскан\w*",
            r"\bортопед\w*",
            r"\bцементн\w*",
            r"\bмост\w*",
            r"\bкульт\w*",
            r"\bвременн\w*\s+коронк\w*",
        ),
        (r"\bканал\w*", r"\bпломб\w*"),
    ),
    (
        "service",
        "Диагностика и осмотр",
        (r"\bтомограф\w*", r"\bкт\b", r"\bснимок\b", r"\bрентген\w*", r"\bоптг\b", r"\bпри[её]м\w*", r"\bконсультац\w*", r"\bосмотр\w*", r"\bдиагност\w*"),
        (),
    ),
]


def classify_service_category(service_name: str) -> Tuple[str, str]:
    """Classifies dental service/product into (item_type, category) using prioritized regex rules."""
    low = (service_name or "").lower().replace("ё", "е")
    for item_type, category, patterns, exclusions in _CLASSIFIER_RULES:
        if any(re.search(pat, low) for pat in patterns):
            if exclusions and any(re.search(ex, low) for ex in exclusions):
                continue
            return item_type, category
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


class _HtmlTableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows: List[List[str]] = []
        self._in_tr = False
        self._in_cell = False
        self._cur_row: List[str] = []
        self._cur_cell: List[str] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        t = tag.lower()
        if t == "tr":
            self._in_tr = True
            self._cur_row = []
        elif t in ("td", "th") and self._in_tr:
            self._in_cell = True
            self._cur_cell = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._in_cell:
            self._in_cell = False
            self._cur_row.append("".join(self._cur_cell).strip())
        elif t == "tr" and self._in_tr:
            self._in_tr = False
            if self._cur_row:
                self.rows.append(self._cur_row)

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cur_cell.append(data)


def detect_tabular_format(raw_bytes: bytes) -> str:
    """Detects actual tabular file format by magic bytes / content rather than filename extension."""
    if raw_bytes.startswith(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"):
        return "xls"
    if raw_bytes.startswith(b"PK\x03\x04") or raw_bytes.startswith(b"PK\x05\x06"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                names = set(zf.namelist())
                if "[Content_Types].xml" in names and any(n.startswith("xl/") for n in names):
                    return "xlsx"
        except Exception:
            pass
    head_text = raw_bytes[:2048].lstrip().decode("utf-8", errors="ignore").lower()
    if "<html" in head_text or "<table" in head_text or "<tr" in head_text:
        return "html"
    return "csv"


def _read_sheet_matrix(filename: str, raw_bytes: bytes) -> List[List[Any]]:
    fmt = detect_tabular_format(raw_bytes)
    matrix: List[List[Any]] = []

    if fmt == "xls":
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
    elif fmt == "xlsx":
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
        ws = wb["Лист1"] if "Лист1" in wb.sheetnames else wb.active
        for row in ws.iter_rows(values_only=True):
            matrix.append(list(row))
    elif fmt == "html":
        text = None
        for enc in ("utf-8", "cp1251"):
            try:
                text = raw_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = raw_bytes.decode("utf-8", errors="replace")
        parser = _HtmlTableParser()
        parser.feed(text)
        matrix = [list(r) for r in parser.rows]
    elif fmt == "csv":
        text = None
        for enc in ("utf-8-sig", "cp1251"):
            try:
                text = raw_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError(f"Неподдерживаемый формат файла: {filename}")
        sample = text[:4096]
        delim = ";" if sample.count(";") >= sample.count(",") else ","
        reader = csv.reader(io.StringIO(text), delimiter=delim)
        for row in reader:
            if row:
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


def _parse_visit_card(
    matrix: List[List[Any]],
    filename: str,
    report: ParseQualityReport,
) -> Optional[List[ParsedVisit]]:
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

            if (low in ("№", "no", "номер") or ("визит" in low and ("№" in low or "номер" in low or re.search(r"визит\s*\d+", low)))) and visit_id is None:
                val_str = _extract_inline_or_right(row, c_idx, (r"визит\s*№?", r"номер\s*визита", r"№"))
                combined = f"{cell_str} {val_str}"
                m_num = re.search(r"(\d{3,12})", val_str) or re.search(r"(?:визит\s*№?\s*|№\s*)(\d{3,12})", combined, re.IGNORECASE)
                if m_num:
                    visit_id = int(m_num.group(1))
                if visit_date is None:
                    visit_date = _parse_date_val(combined)

            elif low.startswith("дата") and visit_date is None:
                val_str = _extract_inline_or_right(row, c_idx, (r"дата\s*визита", r"дата"))
                visit_date = _parse_date_val(val_str or cell_str)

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

            elif re.match(r"^пациент\b", low) and "автор" not in low and "врач" not in low:
                val = _extract_inline_or_right(row, c_idx, (r"пациент",))
                if val and not patient_full_inline:
                    patient_full_inline = val

            elif re.match(r"^автор\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"автор(?:\s*визита)?",))
                if val and not author:
                    author = val

            elif re.match(r"^(?:лечащий\s+)?врач\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"(?:лечащий\s+)?врач",))
                if val and not header_doctor:
                    header_doctor = val

            elif re.match(r"^(?:комментарий|примечание)\b", low):
                val = _extract_inline_or_right(row, c_idx, (r"комментарий", r"примечание"))
                if val:
                    raw_comment = val
                break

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
        report.skipped_missing_date += 1
        return []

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
            ) or header_doctor or ""
            if not raw_doc:
                report.empty_doctor_count += 1
            doctor_name = normalize_doctor_name(raw_doc)

            qty_idx = table_cols.get("qty")
            raw_qty = _parse_float(row[qty_idx]) if qty_idx is not None and qty_idx < len(row) else 1.0
            qty = round(raw_qty, 3) if raw_qty > 0 else 1.0
            if qty != int(qty):
                report.fractional_qty_count += 1

            price_idx = table_cols.get("price")
            price = _parse_float(row[price_idx]) if price_idx is not None and price_idx < len(row) else 0.0

            sum_idx = table_cols.get("sum")
            raw_sum_cell = row[sum_idx] if sum_idx is not None and sum_idx < len(row) else None
            has_explicit_sum = raw_sum_cell is not None and str(raw_sum_cell).strip() != ""
            line_sum = _parse_float(raw_sum_cell) if has_explicit_sum else 0.0
            if not has_explicit_sum and price > 0:
                line_sum = round(price * qty, 2)
            if price == 0 and line_sum > 0 and qty > 0:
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
            report.valid_rows += 1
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


def _parse_tabular_export(
    matrix: List[List[Any]],
    filename: str,
    report: ParseQualityReport,
) -> List[ParsedVisit]:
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
        vdate = _parse_date_val(get_c("visit_date", ""))
        if vdate is None:
            report.skipped_missing_date += 1
            continue

        vid_raw = str(get_c("visit_id", "")).strip()
        m_vid = re.search(r"(\d+)", vid_raw)
        visit_id = int(m_vid.group(1)) if m_vid else int(
            hashlib.sha256(f"{pid}:{vdate}:{filename}".encode()).hexdigest()[:8], 16
        )
        raw_doc = str(get_c("doctor", "")).strip()
        if not raw_doc:
            report.empty_doctor_count += 1
        doctor_name = normalize_doctor_name(raw_doc)
        service_name = str(get_c("service", "")).strip()
        raw_qty = _parse_float(get_c("qty", 1.0))
        qty = round(raw_qty, 3) if raw_qty > 0 else 1.0
        if qty != int(qty):
            report.fractional_qty_count += 1

        price = _parse_float(get_c("price", 0))
        sum_idx = cols.get("sum")
        raw_sum_cell = row[sum_idx] if sum_idx is not None and sum_idx < len(row) else None
        has_explicit_sum = raw_sum_cell is not None and str(raw_sum_cell).strip() != ""
        line_sum = _parse_float(raw_sum_cell) if has_explicit_sum else 0.0
        if not has_explicit_sum and price > 0:
            line_sum = round(price * qty, 2)
        if price == 0 and line_sum > 0 and qty > 0:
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
                author=None,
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
            report.valid_rows += 1
            v.total_sum = round(v.total_sum + line_sum, 2)
            if v.total_sum > 0:
                v.is_empty_visit = 0

    if not grouped and report.skipped_missing_date == 0:
        raise ValueError(f"В файле {filename} не найдено записей о визитах")
    return list(grouped.values())


def parse_clinic_excel_with_report(filename: str, raw_bytes: bytes) -> ParseQualityReport:
    """Parses a clinic tabular file and returns both visits and a structured data-quality report."""
    report = ParseQualityReport()
    matrix = _read_sheet_matrix(filename, raw_bytes)
    if not matrix:
        raise ValueError(f"Пустой лист в файле {filename}")

    card_visits = _parse_visit_card(matrix, filename, report)
    if card_visits is not None:
        report.visits = card_visits
        return report

    report.visits = _parse_tabular_export(matrix, filename, report)
    return report


def parse_clinic_excel(filename: str, raw_bytes: bytes) -> List[ParsedVisit]:
    """Parses a single 'Ильфа' .xls/.xlsx/.html/.csv file into normalized ParsedVisit objects."""
    return parse_clinic_excel_with_report(filename, raw_bytes).visits
