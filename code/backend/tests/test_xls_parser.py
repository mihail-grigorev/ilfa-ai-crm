import io
import unittest
from datetime import date

import openpyxl
import xlwt

from app.services.xls_parser import make_patient_id, normalize_fio, parse_clinic_excel


def build_ilfa_card_xls(
    visit_no: str,
    visit_date: str,
    author: str,
    patient: str,
    comment: str,
    items: list,
    total_row_val: float | None = None,
) -> bytes:
    wb = xlwt.Workbook(encoding="utf-8")
    ws = wb.add_sheet("Лист1")
    ws.write(0, 0, "Сеть стоматологических клиник «Ильфа»")
    ws.write(2, 0, "Визит №")
    ws.write(2, 1, visit_no)
    ws.write(3, 0, "Дата визита:")
    ws.write(3, 1, visit_date)
    ws.write(4, 0, "Автор:")
    ws.write(4, 1, author)
    ws.write(5, 0, "Пациент:")
    ws.write(5, 1, patient)
    ws.write(6, 0, "Комментарий:")
    ws.write(6, 1, comment)

    # Empty row 7, then services table header at row 8
    headers = ["Услуга / Товар", "Врач", "Кол-во", "Цена", "Сумма"]
    for c_idx, h in enumerate(headers):
        ws.write(8, c_idx, h)

    r_idx = 9
    for srv, doc, qty, price, s in items:
        ws.write(r_idx, 0, srv)
        ws.write(r_idx, 1, doc)
        ws.write(r_idx, 2, qty)
        ws.write(r_idx, 3, price)
        ws.write(r_idx, 4, s)
        r_idx += 1

    if total_row_val is not None:
        ws.write(r_idx + 1, 0, "Итого по визиту:")
        ws.write(r_idx + 1, 4, total_row_val)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TestIlfaXlsParser(unittest.TestCase):
    def test_same_patient_dedup_and_no_author_confusion(self):
        xls1 = build_ilfa_card_xls(
            visit_no="104927",
            visit_date="12.10.2026",
            author="Администратор Смирнова",
            patient="  Иванов   Пётр  Сергеевич ",
            comment="ЖДЕМ РАБОТУ, скан под коронки, списать остаток 2750",
            items=[
                ("3D-сканирование челюсти", "Др. Громов А.С.", 1, 6500, 6500),
                ("Снятие слепков", "Др. Громов А.С.", 1, 3500, 3500),
            ],
            total_row_val=10000,
        )
        xls2 = build_ilfa_card_xls(
            visit_no="105100",
            visit_date="18.11.2026",
            author="Администратор Ким",
            patient="иванов петр сергеевич!!",
            comment="Повторная примерка",
            items=[
                ("Фиксация коронки", "Др. Громов А.С.", 1, 24000, 24000),
            ],
            total_row_val=24000,
        )

        v1 = parse_clinic_excel("visit_104927.xls", xls1)[0]
        v2 = parse_clinic_excel("visit_105100.xls", xls2)[0]

        self.assertEqual(v1.visit_id, 104927)
        self.assertEqual(v1.visit_date, date(2026, 10, 12))
        self.assertEqual(v1.author, "Администратор Смирнова")
        self.assertEqual(v1.last_name, "Иванов")
        self.assertEqual(v1.first_name, "Пётр")
        self.assertEqual(v1.middle_name, "Сергеевич")
        self.assertIsNone(v1.phone)
        self.assertEqual(len(v1.items), 2)
        self.assertEqual(v1.total_sum, 10000.0)
        self.assertEqual(v1.is_empty_visit, 0)
        self.assertIn("2750", v1.raw_comment)

        # Must merge to exact same patient_id despite casing, ё/е, spaces, punctuation
        self.assertEqual(v1.patient_id, v2.patient_id)
        self.assertEqual(v1.patient_id, make_patient_id("Иванов Петр Сергеевич"))
        self.assertEqual(normalize_fio("  Иванов   Пётр! "), "иванов петр")
        self.assertEqual(v2.total_sum, 24000.0)

    def test_empty_visit_and_inline_header_labels(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Лист1"
        ws["A1"] = "Визит № 99881 от 20.11.2026"
        ws["A2"] = "Автор: Регистратор Кузнецова"
        ws["A3"] = "Пациент: Орлова Мария Викторовна"
        ws["A4"] = "Комментарий: Просил не беспокоить до июня, уехал в командировку"
        ws.append([])
        ws.append(["Услуга", "Врач", "Кол-во", "Цена", "Сумма"])
        ws.append(["Итого", "", "", "", 0])

        buf = io.BytesIO()
        wb.save(buf)

        visits = parse_clinic_excel("empty_visit.xlsx", buf.getvalue())
        self.assertEqual(len(visits), 1)
        v = visits[0]
        self.assertEqual(v.visit_id, 99881)
        self.assertEqual(v.visit_date, date(2026, 11, 20))
        self.assertEqual(v.last_name, "Орлова")
        self.assertEqual(v.first_name, "Мария")
        self.assertEqual(v.middle_name, "Викторовна")
        self.assertEqual(v.is_empty_visit, 1)
        self.assertEqual(v.total_sum, 0.0)
        self.assertEqual(len(v.items), 0)
        self.assertIn("до июня", v.raw_comment)

    def test_doctor_and_author_do_not_override_patient(self):
        wb = xlwt.Workbook(encoding="utf-8")
        ws = wb.add_sheet("Лист1")
        ws.write(0, 0, "Визит № 55112")
        ws.write(1, 0, "Дата")
        ws.write(1, 1, "25.11.2026")
        ws.write(2, 0, "Автор")
        ws.write(2, 1, "Сидорова А.А.")
        ws.write(3, 0, "Врач")
        ws.write(3, 1, "Др. Белова М.И.")
        ws.write(4, 0, "Пациент")
        ws.write(4, 1, "Козлов Дмитрий Олегович")
        ws.write(5, 0, "Комментарий")
        ws.write(5, 1, "")
        ws.write(7, 0, "Наименование услуги")
        ws.write(7, 1, "Кол-во")
        ws.write(7, 2, "Цена")
        ws.write(7, 3, "Сумма")
        ws.write(8, 0, "Профгигиена AirFlow")
        ws.write(8, 1, 1)
        ws.write(8, 2, 6800)
        ws.write(8, 3, 6800)
        buf = io.BytesIO()
        wb.save(buf)

        v = parse_clinic_excel("card_55112.xls", buf.getvalue())[0]
        self.assertEqual(v.last_name, "Козлов")
        self.assertEqual(v.first_name, "Дмитрий")
        self.assertEqual(v.middle_name, "Олегович")
        self.assertEqual(v.items[0].doctor_name, "Др. Белова М.И.")
        self.assertEqual(v.total_sum, 6800.0)
        self.assertEqual(v.raw_comment, "")

    def test_real_ilfa_anonymized_format_and_zero_sum_discount(self):
        wb = xlwt.Workbook(encoding="utf-8")
        ws = wb.add_sheet("Лист1")
        ws.write(0, 0, "№")
        ws.write(0, 1, 104927)
        ws.write(1, 0, "Дата визита")
        ws.write(1, 1, "25.10.2025")
        ws.write(2, 0, "Склад")
        ws.write(3, 0, "Фамилия")
        ws.write(3, 1, "Фамилия 9")
        ws.write(4, 0, "Имя")
        ws.write(4, 1, "Имя 9")
        ws.write(5, 0, "Пол")
        ws.write(5, 1, "Жен")
        ws.write(6, 0, "Контрагент")
        ws.write(7, 0, "Автор")
        ws.write(7, 1, "ООО ЦСС Ильфа")
        ws.write(8, 0, "Комментарий")
        ws.write(8, 1, "ЖДЕМ РАБОТУ скан под коронки списать остаток 2750")
        ws.write(10, 0, "Товары и услуги")
        for c_i, h in enumerate(["Наименование", "Врач", "Количество", "Цена", "Сумма"]):
            ws.write(11, c_i, h)
        ws.write(12, 0, "Сканирование зубов(1 челюсть)")
        ws.write(12, 1, "ОСМАНОВ ИЛЬЯС НАРИМАНОВИЧ")
        ws.write(12, 2, 1)
        ws.write(12, 3, 4000)
        ws.write(12, 4, 0)  # 100% discount / free scan!
        ws.write(13, 0, "Фиксация коронки цементная")
        ws.write(13, 1, "ОСМАНОВ ИЛЬЯС НАРИМАНОВИЧ")
        ws.write(13, 2, 3)
        ws.write(13, 3, 1000)
        ws.write(13, 4, 3000)

        buf = io.BytesIO()
        wb.save(buf)
        v = parse_clinic_excel("Визит № 104927.xls", buf.getvalue())[0]
        self.assertEqual(v.visit_id, 104927)
        self.assertEqual(v.patient_fio, "Фамилия 9 Имя 9")
        self.assertEqual(v.gender, "Жен")
        self.assertEqual(v.items[0].doctor_name, "Османов Ильяс Нариманович")
        self.assertEqual(v.items[0].line_sum, 0.0)
        self.assertEqual(v.total_sum, 3000.0)


if __name__ == "__main__":
    unittest.main()
