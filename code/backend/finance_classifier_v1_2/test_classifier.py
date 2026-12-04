import csv
import json
import tempfile
import unittest

from decimal import Decimal
from pathlib import Path

from classifier import (
    PAYMENT, ADVANCE, DEBT, REFUND, INSTALLMENT, DISCOUNT,
    WRITE_OFF, INVOICE, AMBIGUOUS,
    TEXT_STATED_RECEIVED, PLANNED, REQUESTED, EXISTING,
    OPEN_CLAIM, ACTIVE_UNKNOWN, APPLIED_TEXT, ISSUED_TEXT,
    REQUIRES_REVIEW,
    classify, classify_all, detect_operation, extract_amounts,
    parse_amount, split_into_parts, export_json, export_csv,
)


class TestAmountParsing(unittest.TestCase):

    def test_integer(self):
        self.assertEqual(extract_amounts("Оплата получена 50000"),
                         [Decimal("50000.00")])

    def test_grouped_spaces(self):
        self.assertEqual(extract_amounts("Оплата 1 150 250 рублей"),
                         [Decimal("1150250.00")])

    def test_thousands(self):
        self.assertEqual(extract_amounts("Вернуть 11 тыс"),
                         [Decimal("11000.00")])

    def test_millions_decimal_comma(self):
        self.assertEqual(extract_amounts("Долг 1,5 млн"),
                         [Decimal("1500000.00")])

    def test_decimal_money(self):
        self.assertEqual(extract_amounts("Оплата 1500,50 руб."),
                         [Decimal("1500.50")])

    def test_ruble_symbol(self):
        self.assertEqual(extract_amounts("Оплата 2500 ₽"),
                         [Decimal("2500.00")])

    def test_million_word(self):
        self.assertEqual(extract_amounts("Оплата 2 миллиона"),
                         [Decimal("2000000.00")])

    def test_thousand_letter_k(self):
        self.assertEqual(extract_amounts("Аванс 100к"),
                         [Decimal("100000.00")])

    def test_short_ruble_suffix(self):
        self.assertEqual(extract_amounts("Доплата 67000 р"),
                         [Decimal("67000.00")])

    def test_bare_number_without_context_is_ignored(self):
        self.assertEqual(extract_amounts("Пациент записан на 50000"), [])

    def test_patient_id_is_ignored(self):
        self.assertEqual(extract_amounts("Пациент № 12500"), [])

    def test_visit_id_is_ignored(self):
        self.assertEqual(extract_amounts("Визит № 104084"), [])

    def test_full_date_is_ignored(self):
        self.assertEqual(extract_amounts("Запись на 29.11.2026"), [])

    def test_short_date_is_ignored(self):
        self.assertEqual(extract_amounts("Перенос с 16.09"), [])

    def test_time_is_ignored(self):
        self.assertEqual(extract_amounts("Прием в 15:30"), [])

    def test_phone_is_ignored(self):
        self.assertEqual(extract_amounts("Телефон +7 999 123-45-67"), [])

    def test_percentage_is_not_money(self):
        self.assertEqual(extract_amounts("Скидка 20%"), [])

    def test_percentage_and_money(self):
        self.assertEqual(
            extract_amounts("Скидка 20%, долг 5 885 руб."),
            [Decimal("5885.00")],
        )

    def test_count_before_writeoff_is_not_money(self):
        self.assertEqual(
            extract_amounts("Удалению 8 списали со счета 618 402"),
            [Decimal("618402.00")],
        )

    def test_date_phone_and_payment(self):
        text = (
            "Пациент № 12500 записан на 29.11.2026. "
            "Телефон: +7 999 123-45-67. "
            "Оплата получена 50000."
        )
        self.assertEqual(extract_amounts(text), [Decimal("50000.00")])

    def test_parse_thousands(self):
        self.assertEqual(parse_amount("613200"), Decimal("613200.00"))

    def test_parse_millions(self):
        self.assertEqual(parse_amount("1,5", "млн"),
                         Decimal("1500000.00"))


class TestOperationDetection(unittest.TestCase):

    def test_payment(self):
        self.assertIn(PAYMENT, detect_operation("Оплата получена 50000"))

    def test_advance(self):
        self.assertIn(ADVANCE, detect_operation("Есть аванс 15000"))

    def test_advance_genitive(self):
        self.assertIn(
            ADVANCE,
            detect_operation("Внесение аванса наличка 613200"),
        )

    def test_debt(self):
        self.assertIn(DEBT, detect_operation("Остаток долга 20000"))

    def test_refund(self):
        self.assertIn(REFUND, detect_operation("Вернуть 11000"))

    def test_installment(self):
        self.assertIn(INSTALLMENT, detect_operation("Рассрочка"))

    def test_discount(self):
        self.assertIn(DISCOUNT, detect_operation("Сделать скидку 5000"))

    def test_writeoff(self):
        self.assertIn(WRITE_OFF, detect_operation("Списание выполнено 5000"))

    def test_invoice(self):
        self.assertIn(
            INVOICE,
            detect_operation("Выставлен счет на оплату 50000"),
        )

    def test_unpaid_debt_is_not_payment(self):
        operations = detect_operation("Не оплатил долг 34000")
        self.assertIn(DEBT, operations)
        self.assertNotIn(PAYMENT, operations)

    def test_no_charge_is_not_payment(self):
        self.assertNotIn(PAYMENT, detect_operation("Прием без оплаты"))

    def test_admin_note_is_not_payment(self):
        self.assertNotIn(
            PAYMENT,
            detect_operation("Не прием для выставления оплаты"),
        )

    def test_advance_writeoff_is_not_new_advance(self):
        operations = detect_operation("Списать с аванса")
        self.assertEqual(operations, [WRITE_OFF])

    def test_payment_from_advance_is_writeoff(self):
        operations = detect_operation("Оплата за прием с аванса")
        self.assertEqual(operations, [WRITE_OFF])

    def test_payment_with_discount_is_one_operation(self):
        operations = detect_operation("Оплата 274050 за лечение со скидкой")
        self.assertEqual(operations, [PAYMENT])

    def test_invoice_does_not_match_account(self):
        self.assertNotIn( INVOICE, detect_operation("Списали со счета 618402"))


class TestClassification(unittest.TestCase):

    def test_payment_received(self):
        event = classify("Оплата получена 50000")
        self.assertEqual(event.operation_type, PAYMENT)
        self.assertEqual(event.status, TEXT_STATED_RECEIVED)
        self.assertEqual(event.amount, Decimal("50000.00"))
        self.assertTrue(event.manual_review)

    def test_payment_planned(self):
        event = classify("Необходимо оплатить 25000")
        self.assertEqual(event.operation_type, PAYMENT)
        self.assertEqual(event.status, PLANNED)
        self.assertEqual(event.amount, Decimal("25000.00"))
        self.assertFalse(event.manual_review)

    def test_take_payment(self):
        event = classify("В день операции ВЗЯТЬ ОПЛАТУ 1150250")
        self.assertEqual(event.operation_type, PAYMENT)
        self.assertEqual(event.status, PLANNED)
        self.assertEqual(event.amount, Decimal("1150250.00"))

    def test_existing_advance(self):
        event = classify("Есть аванс 15000")
        self.assertEqual(event.operation_type, ADVANCE)
        self.assertEqual(event.status, EXISTING)
        self.assertEqual(event.amount, Decimal("15000.00"))

    def test_advance_requires_review(self):
        event = classify("Внесение аванса наличка 613200")
        self.assertEqual(event.operation_type, ADVANCE)
        self.assertEqual(event.status, REQUIRES_REVIEW)
        self.assertEqual(event.amount, Decimal("613200.00"))
        self.assertTrue(event.manual_review)

    def test_advance_planned(self):
        event = classify("Должна внести 100к аванс на коронки")
        self.assertEqual(event.operation_type, ADVANCE)
        self.assertEqual(event.status, PLANNED)
        self.assertEqual(event.amount, Decimal("100000.00"))

    def test_debt(self):
        event = classify("Остаток долга 20000")
        self.assertEqual(event.operation_type, DEBT)
        self.assertEqual(event.status, OPEN_CLAIM)
        self.assertEqual(event.amount, Decimal("20000.00"))
        self.assertTrue(event.manual_review)

    def test_unpaid_debt(self):
        event = classify("Не оплатил долг 34000")
        self.assertEqual(event.operation_type, DEBT)
        self.assertEqual(event.status, OPEN_CLAIM)
        self.assertEqual(event.amount, Decimal("34000.00"))

    def test_refund_requested(self):
        event = classify("Вернуть только 11 тыс")
        self.assertEqual(event.operation_type, REFUND)
        self.assertEqual(event.status, REQUESTED)
        self.assertEqual(event.amount, Decimal("11000.00"))

    def test_negated_refund(self):
        self.assertEqual(classify_all("Не возвращать деньги"), [])

    def test_installment(self):
        event = classify("Рассрочка")
        self.assertEqual(event.operation_type, INSTALLMENT)
        self.assertEqual(event.status, ACTIVE_UNKNOWN)

    def test_discount_planned(self):
        event = classify("Сделать скидку 1425 руб")
        self.assertEqual(event.operation_type, DISCOUNT)
        self.assertEqual(event.status, PLANNED)
        self.assertEqual(event.amount, Decimal("1425.00"))

    def test_discount_percentage_has_no_money_amount(self):
        event = classify("Скидка 20% на гигиену")
        self.assertEqual(event.operation_type, DISCOUNT)
        self.assertIsNone(event.amount)
        self.assertTrue(event.manual_review)

    def test_writeoff_applied(self):
        event = classify("Списание выполнено 5000")
        self.assertEqual(event.operation_type, WRITE_OFF)
        self.assertEqual(event.status, APPLIED_TEXT)

    def test_writeoff_from_advance(self):
        event = classify("Списали с аванса 5000")
        self.assertEqual(event.operation_type, WRITE_OFF)
        self.assertEqual(event.amount, Decimal("5000.00"))
        self.assertEqual(event.status, APPLIED_TEXT)

    def test_invoice_issued(self):
        event = classify("Выставлен счет на оплату 50000")
        self.assertEqual(event.operation_type, INVOICE)
        self.assertEqual(event.status, ISSUED_TEXT)
        self.assertEqual(event.amount, Decimal("50000.00"))

    def test_surcharge_requires_review(self):
        event = classify("Доплата 67000")
        self.assertEqual(event.operation_type, PAYMENT)
        self.assertEqual(event.amount, Decimal("67000.00"))
        self.assertEqual(event.status, REQUIRES_REVIEW)

    def test_surcharge_planned(self):
        event = classify("Сказать о доплате 1250")
        self.assertEqual(event.operation_type, PAYMENT)
        self.assertEqual(event.amount, Decimal("1250.00"))
        self.assertEqual(event.status, PLANNED)

    def test_free_appointment_is_not_payment(self):
        self.assertEqual(classify_all("Прием без оплаты"), [])

    def test_admin_note_is_not_payment(self):
        self.assertEqual(
            classify_all("Не прием для выставления оплаты"),
            [],
        )

    def test_payment_from_advance_becomes_writeoff(self):
        events = classify_all("Оплата за прием с аванса")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].operation_type, WRITE_OFF)

    def test_payment_with_discount_is_not_ambiguous(self):
        events = classify_all("Оплата 274050 за лечение со скидкой")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].operation_type, PAYMENT)
        self.assertEqual(events[0].amount, Decimal("274050.00"))

    def test_multiple_events_by_sentence(self):
        events = classify_all(
            "Оплата получена 50000. Остаток долга 20000."
        )
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0].operation_type, PAYMENT)
        self.assertEqual(events[1].operation_type, DEBT)

    def test_multiple_events_with_and(self):
        events = classify_all(
            "Оплата получена 50000 и остаток долга 20000"
        )
        self.assertEqual(len(events), 2)

    def test_multiple_events_with_comma(self):
        events = classify_all("Вернуть 11000, остаток долга 20000")
        self.assertEqual(len(events), 2)

    def test_multiple_events_with_millions(self):
        events = classify_all("Вернуть 1,5 млн и долг 20000")
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0].amount, Decimal("1500000.00"))
        self.assertEqual(events[1].amount, Decimal("20000.00"))

    def test_newline_splits_events(self):
        events = classify_all("Оплата 50000\nОстаток долга 20000")
        self.assertEqual(len(events), 2)

    def test_multiple_amounts_need_review(self):
        event = classify("Оплата 50000 и 20000")
        self.assertEqual(event.operation_type, PAYMENT)
        self.assertIsNone(event.amount)
        self.assertTrue(event.manual_review)

    def test_unknown_text(self):
        self.assertEqual(classify_all("Пациент перенес запись"), [])

    def test_provenance(self):
        event = classify_all(
            "Оплата получена 50000",
            source_file="visits.xlsx",
            visit_id="123",
            sheet_name="Лист1",
            cell="B9",
        )[0]
        self.assertEqual(event.source_file, "visits.xlsx")
        self.assertEqual(event.visit_id, "123")
        self.assertEqual(event.sheet_name, "Лист1")
        self.assertEqual(event.cell, "B9")

    def test_decimal_serialization(self):
        event = classify("Оплата получена 50000")
        self.assertEqual(event.to_dict()["amount"], "50000.00")

    def test_legacy_wrapper_ambiguous(self):
        event = classify("Оплата получена 50000. Рассрочка.")
        self.assertEqual(event.operation_type, AMBIGUOUS)
        self.assertTrue(event.manual_review)


class TestSplitting(unittest.TestCase):

    def test_split_sentence(self):
        self.assertEqual(
            len(split_into_parts("Оплата 50000. Долг 20000.")),
            2,
        )

    def test_split_and(self):
        self.assertEqual(
            len(split_into_parts("Оплата 50000 и долг 20000")),
            2,
        )

    def test_split_comma(self):
        self.assertEqual(
            len(split_into_parts("Вернуть 11000, остаток долга 20000")),
            2,
        )

    def test_split_newline(self):
        self.assertEqual(
            len(split_into_parts("Оплата 50000\nДолг 20000")),
            2,
        )


class TestExport(unittest.TestCase):

    def setUp(self):
        self.events = classify_all(
            "Оплата получена 50000. Остаток долга 20000."
        )
        self.temp_dir = tempfile.TemporaryDirectory()
        self.output_dir = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_json_export(self):
        path = self.output_dir / "results.json"
        export_json(self.events, path)
        self.assertTrue(path.exists())
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["amount"], "50000.00")

    def test_csv_export(self):
        path = self.output_dir / "results.csv"
        export_csv(self.events, path)
        self.assertTrue(path.exists())
        with path.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["operation_type"], PAYMENT)

    def test_empty_csv_export(self):
        path = self.output_dir / "empty.csv"
        export_csv([], path)
        self.assertFalse(path.exists())


class TestRealDataRegressions(unittest.TestCase):

    def test_prepaid_advance_future(self):
        event = classify("лечение должна внести предоплату 338 950 р.")
        self.assertEqual(event.operation_type, ADVANCE)
        self.assertEqual(event.status, PLANNED)
        self.assertEqual(event.amount, Decimal("338950.00"))

    def test_advance_amount_before_word(self):
        event = classify("Внесение 175000 АВАНС по плану")
        self.assertEqual(event.operation_type, ADVANCE)
        self.assertEqual(event.status, REQUIRES_REVIEW)
        self.assertEqual(event.amount, Decimal("175000.00"))

    def test_advance_cash_amount(self):
        event = classify("ВНЕСЕНИЕ 500 000 АВАНС НАЛИЧКА")
        self.assertEqual(event.operation_type, ADVANCE)
        self.assertEqual(event.amount, Decimal("500000.00"))
        self.assertTrue(event.manual_review)

    def test_advance_future_amount(self):
        event = classify("ВНЕСЕТ 95000 на АВАНС по хирургии")
        self.assertEqual(event.operation_type, ADVANCE)
        self.assertEqual(event.status, PLANNED)
        self.assertEqual(event.amount, Decimal("95000.00"))

    def test_take_advance(self):
        event = classify("Взять Аванс на имплантацию минимум 30 000")
        self.assertEqual(event.operation_type, ADVANCE)
        self.assertEqual(event.status, PLANNED)
        self.assertEqual(event.amount, Decimal("30000.00"))

    def test_no_payment_free_consultation(self):
        self.assertEqual(classify_all("Конс без оплаты"), [])

    def test_payment_and_installment_are_reviewed_separately(self):
        events = classify_all("ОПЛАЧЕНО РАССРОЧКА")
        self.assertEqual(
            {event.operation_type for event in events},
            {PAYMENT, INSTALLMENT},
        )
        self.assertTrue(all(event.manual_review for event in events))


if __name__ == "__main__":
    unittest.main(verbosity=2)

class TestV12RegressionCases(unittest.TestCase):
    def test_k_suffix_amount(self):
        self.assertEqual(extract_amounts("Доплатить 39К"), [Decimal("39000.00")])

    def test_thousand_suffix_with_space(self):
        self.assertEqual(extract_amounts("Оплата 39 тыс. руб."), [Decimal("39000.00")])

    def test_amount_does_not_read_percent(self):
        self.assertEqual(extract_amounts("Скидка 20%"), [])

    def test_no_payment_negative(self):
        self.assertEqual(detect_operation("Прием без оплаты"), [])

    def test_existing_advance_writeoff(self):
        self.assertEqual(detect_operation("Списать с аванса 3000"), [WRITE_OFF])


class TestEvaluator(unittest.TestCase):
    def test_amount_missing_prediction_counts_as_fn(self):
        from evaluate_labels import evaluate
        result = evaluate([{
            "gold_operation": "PAYMENT", "predicted_operations": "PAYMENT",
            "gold_amount": "1000", "predicted_amount": "",
        }])
        self.assertEqual(result["amounts"]["missed_amounts"], 1)
        self.assertEqual(result["amounts"]["recall"], 0.0)

    def test_unexpected_amount_counts_as_fp(self):
        from evaluate_labels import evaluate
        result = evaluate([{
            "gold_operation": "NONE", "predicted_operations": "NONE",
            "gold_amount": "", "predicted_amount": "1000",
        }])
        self.assertEqual(result["amounts"]["false_positive_amounts"], 1)
        self.assertEqual(result["amounts"]["precision"], 0.0)

    def test_none_is_a_reviewed_negative(self):
        from evaluate_labels import evaluate
        result = evaluate([{"gold_operation": "NONE", "predicted_operations": ""}])
        self.assertEqual(result["reviewed_rows"], 1)
        self.assertEqual(result["operation_exact_set_match"]["rate"], 1.0)
