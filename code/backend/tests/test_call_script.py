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
            categories=["Ортодонтия"],
        )
        crowns = build_call_script(
            analysis,
            first_name="Иван",
            visit_date=date(2026, 6, 20),
            categories=["Ортопедия и коронки"],
        )

        opening, personalized = braces.split("\n\n")
        self.assertNotIn("Анна", opening)
        self.assertIn("После подтверждения личности", personalized)
        self.assertIn("Анна, вы были на приёме 17.04.2026", personalized)
        self.assertIn("у ортодонта", personalized)
        self.assertNotIn("3200", braces)
        self.assertIn("Иван, вы были на приёме 20.06.2026", crowns)
        self.assertIn("у стоматолога-ортопеда", crowns)

    def test_missing_visit_details_are_omitted_but_purpose_is_preserved(self):
        analysis = rule_based_analyze("", 0, 180, hygiene_only=True)
        script = build_call_script(analysis, first_name="", visit_date=None, categories=[])

        self.assertIn("После профгигиены", script)
        self.assertNotIn("Вы были на приёме", script)

    def test_preserves_model_generated_script(self):
        script = build_call_script(
            {"llm_provider": "ollama", "call_script": "Текст от модели"},
            first_name="Анна",
            visit_date=date(2026, 4, 17),
            categories=[],
        )
        self.assertEqual(script, "Текст от модели")
