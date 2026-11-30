import io
import os
import sys
import unittest
from unittest.mock import MagicMock
import zipfile

import xlwt

os.environ.setdefault("POSTGRES_PASSWORD", "test_pg")
os.environ.setdefault("CLICKHOUSE_PASSWORD", "test_ch")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_at_least_32_chars_long")
os.environ.setdefault("PII_HASH_SALT", "test_pii_salt_at_least_16_chars")

if "psycopg2" not in sys.modules:
    try:
        import psycopg2  # noqa: F401
    except ImportError:
        sys.modules["psycopg2"] = MagicMock()

from app.services.etl import sanitize_excel_cell, unpack_excel_entries
from app.services.pii_guard import scrub_pii
from app.services.xls_parser import classify_service_category, parse_clinic_excel_with_report


class TestSecurityAndEtl(unittest.TestCase):
    def test_classifier_priorities_and_exclusions(self):
        self.assertEqual(classify_service_category("Удаление зубных отложений ультразвуком"), ("service", "Профгигиена"))
        self.assertEqual(classify_service_category("Анестезия аппликационная с эпинефрином"), ("service", "Анестезия"))
        self.assertEqual(classify_service_category("Временная пломба в канал"), ("service", "Эндодонтия"))

    def test_pii_guard_10digit_lowercase_and_stopwords(self):
        text = "Ждем Вас на осмотр, Коронка Циркониевая готова. Пациент иванова м.п., тел 9991234567"
        cleaned = scrub_pii(text, patient_id="abc123")
        self.assertIn("Ждем Вас", cleaned)
        self.assertIn("Коронка Циркониевая", cleaned)
        self.assertNotIn("иванова м.п.", cleaned)
        self.assertNotIn("9991234567", cleaned)
        self.assertIn("[ТЕЛЕФОН]", cleaned)
        self.assertIn("[ПАЦИЕНТ abc123]", cleaned)

    def test_xlsx_formula_injection_sanitization(self):
        self.assertEqual(sanitize_excel_cell("=CMD|'/C calc'!A0"), "'=CMD|'/C calc'!A0")
        self.assertEqual(sanitize_excel_cell("+1+1"), "'+1+1")
        self.assertEqual(sanitize_excel_cell("-5"), "'-5")
        self.assertEqual(sanitize_excel_cell("@SUM(A1:A2)"), "'@SUM(A1:A2)")
        self.assertEqual(sanitize_excel_cell("Обычный текст"), "Обычный текст")

    def test_zip_path_traversal_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../../evil.xls", b"dummy")
        with self.assertRaises(ValueError):
            unpack_excel_entries("evil.zip", buf.getvalue())

    def test_parser_no_silent_defaults_and_html_magic_bytes(self):
        # 1. Missing date -> skipped, not date.today()
        wb = xlwt.Workbook(encoding="utf-8")
        ws = wb.add_sheet("Лист1")
        ws.write(0, 0, "№")
        ws.write(0, 1, 777)
        ws.write(1, 0, "Пациент")
        ws.write(1, 1, "Тестов Тест")
        buf = io.BytesIO()
        wb.save(buf)
        rep = parse_clinic_excel_with_report("nodate.xls", buf.getvalue())
        self.assertEqual(len(rep.visits), 0)
        self.assertEqual(rep.skipped_missing_date, 1)

        # 2. Fractional qty & empty doctor (not author) & HTML format with .xls extension
        html = (
            "<html><table>"
            "<tr><td>Визит № 888</td><td></td></tr>"
            "<tr><td>Дата визита: 10.10.2025</td><td></td></tr>"
            "<tr><td>Автор: ООО ЦСС Ильфа</td><td></td></tr>"
            "<tr><td>Пациент: Смирнов Олег</td><td></td></tr>"
            "<tr><td>Наименование</td><td>Врач</td><td>Кол-во</td><td>Цена</td><td>Сумма</td></tr>"
            "<tr><td>Временная пломба в канал</td><td></td><td>0.5</td><td>2000</td><td>1000</td></tr>"
            "</table></html>"
        ).encode("utf-8")
        rep2 = parse_clinic_excel_with_report("fake_ext.xls", html)
        self.assertEqual(len(rep2.visits), 1)
        item = rep2.visits[0].items[0]
        self.assertEqual(item.doctor_name, "Не указан")
        self.assertEqual(item.qty, 0.5)
        self.assertEqual(item.category, "Эндодонтия")
        self.assertEqual(rep2.empty_doctor_count, 1)
        self.assertEqual(rep2.fractional_qty_count, 1)
