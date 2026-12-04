import os
import unittest
from pathlib import Path

os.environ.setdefault("POSTGRES_PASSWORD", "test_pg")
os.environ.setdefault("CLICKHOUSE_PASSWORD", "test_ch")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_at_least_32_chars_long")
os.environ.setdefault("PII_HASH_SALT", "test_pii_salt_at_least_16_chars")

from app.config import settings
from app.services.finance_shadow import classify_comment, comment_digest


class FinanceShadowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings.FINANCE_CLASSIFIER_PATH = str(Path(__file__).resolve().parents[1] / "finance_classifier_v1_2")

    def test_adapter_does_not_return_raw_comment(self):
        source = "Иванова Анна, телефон 9991234567: списать остаток 2 750 руб"
        result = classify_comment(source)
        self.assertEqual(result[0]["operation_type"], "WRITE_OFF")
        self.assertNotIn("Иванова", str(result))
        self.assertNotIn("source_text", str(result))

    def test_comment_digest_is_stable(self):
        self.assertEqual(comment_digest("оплата 1000"), comment_digest("оплата 1000"))
