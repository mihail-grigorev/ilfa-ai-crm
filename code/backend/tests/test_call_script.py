from datetime import date
from unittest import TestCase

from app.services.call_script import build_call_script
from app.services.llm_service import rule_based_analyze


class CallScriptTest(TestCase):
    def test_incomplete_treatment_script_uses_patient_and_visit_context(self):
        analysis = rule_based_analyze("ждём работу, остаток 3200 руб.", 0, 0)
        braces = build_call_script(
            analysis,
            first_name="Анна",
            visit_date=date(2026, 4, 17),
            services=[("Активация брекет-системы", "Ортодонтия")],
        )
        crowns = build_call_script(
            analysis,
            first_name="Иван",
            visit_date=date(2026, 6, 20),
            services=[("Временная коронка", "Ортопедия и коронки")],
        )

        opening, personalized = braces.split("\n\n")
        self.assertIn("Анна, здравствуйте", opening)
        self.assertNotIn("подтверждения личности", braces)
        self.assertIn("приёма 17.04.2026", personalized)
        self.assertIn("к ортодонту", personalized)
        self.assertIn("проверить состояние брекетов", personalized)
        self.assertNotIn("3200", braces)
        self.assertIn("Иван, здравствуйте", crowns)
        self.assertIn("приёма 20.06.2026", crowns)
        self.assertIn("к стоматологу-ортопеду", crowns)
        self.assertIn("проверить состояние коронки", crowns)

    def test_missing_visit_details_are_omitted_but_purpose_is_preserved(self):
        analysis = rule_based_analyze("", 0, 180, hygiene_only=True)
        script = build_call_script(analysis, first_name="", visit_date=None, services=[])

        self.assertIn("осмотр после профгигиены", script)
        self.assertNotIn("вашего приёма", script)

    def test_follow_up_after_root_canal_treatment(self):
        analysis = rule_based_analyze("", 0, 120)
        script = build_call_script(
            analysis,
            first_name="Анна",
            visit_date=date(2026, 4, 17),
            services=[("Пломбирование корневого канала", "Эндодонтия")],
        )
        self.assertIn("к стоматологу-терапевту", script)
        self.assertIn("проверить состояние зуба после лечения каналов", script)

    def test_mixed_treatments_do_not_infer_an_unconfirmed_specialty(self):
        analysis = rule_based_analyze("ждём работу", 0, 0)
        script = build_call_script(
            analysis,
            first_name="Анна",
            visit_date=date(2026, 4, 17),
            services=[("Элайнеры", "Ортодонтия"), ("Временная коронка", "Ортопедия и коронки")],
        )
        self.assertIn("у лечащего стоматолога", script)
        self.assertNotIn("коронки", script)
        self.assertNotIn("элайнер", script)

    def test_preserves_model_generated_script(self):
        script = build_call_script(
            {"llm_provider": "ollama", "call_script": "Текст от модели"},
            first_name="Анна",
            visit_date=date(2026, 4, 17),
            services=[],
        )
        self.assertEqual(script, "Текст от модели")
