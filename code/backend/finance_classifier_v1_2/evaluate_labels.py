"""Evaluate classifier predictions against independently reviewed CSV labels.

Expected columns: predicted_operations, gold_operation, predicted_amount,
gold_amount. Optional status columns are evaluated when present.
Empty gold_operation means the row is not reviewed; NONE means reviewed and
confirmed to contain no financial operation.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


def split_labels(value: str | None) -> set[str]:
    value = (value or "").strip()
    if not value or value.upper() == "NONE":
        return set()
    return {part.strip().upper() for part in value.split("|") if part.strip()}


def dec(value: str | None) -> Decimal | None:
    raw = (value or "").strip().replace("\u00a0", "").replace(" ", "").replace(",", ".")
    if not raw:
        return None
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def div(a: int, b: int) -> float:
    return a / b if b else 0.0


def prf(tp: int, fp: int, fn: int) -> dict[str, float | int]:
    p, r = div(tp, tp + fp), div(tp, tp + fn)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p,
            "recall": r, "f1": div(2 * p * r, p + r)}


def evaluate(rows: list[dict[str, str]]) -> dict[str, Any]:
    reviewed = [r for r in rows if (r.get("gold_operation") or "").strip()]
    if not reviewed:
        raise ValueError("Нет размеченных строк: заполните gold_operation; NONE означает проверенное отсутствие операции.")

    op_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    exact = 0
    status_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    status_reviewed = 0
    amount_gold_n = amount_pred_n = amount_tp = amount_fp = amount_fn = 0
    amount_exact_rows = 0
    amount_mismatches: list[dict[str, Any]] = []
    operation_mismatches: list[dict[str, Any]] = []

    for idx, row in enumerate(reviewed, start=2):
        gold = split_labels(row.get("gold_operation"))
        pred = split_labels(row.get("predicted_operations"))
        if gold == pred:
            exact += 1
        else:
            operation_mismatches.append({"csv_line": idx, "gold": sorted(gold), "predicted": sorted(pred),
                                         "source_text": row.get("source_text", row.get("comment", ""))})
        for label in gold | pred:
            if label in gold and label in pred:
                op_counts[label]["tp"] += 1
            elif label in pred:
                op_counts[label]["fp"] += 1
            else:
                op_counts[label]["fn"] += 1

        gs, ps = (row.get("gold_status") or "").strip().upper(), (row.get("predicted_statuses") or row.get("predicted_status") or "").strip().upper()
        if gs:
            status_reviewed += 1
            for label in {gs, ps} - {""}:
                if label == gs == ps:
                    status_counts[label]["tp"] += 1
                elif label == ps:
                    status_counts[label]["fp"] += 1
                elif label == gs:
                    status_counts[label]["fn"] += 1

        ga, pa = dec(row.get("gold_amount")), dec(row.get("predicted_amount"))
        if ga is not None:
            amount_gold_n += 1
        if pa is not None:
            amount_pred_n += 1
        if ga is not None and pa is not None and ga == pa:
            amount_tp += 1
            amount_exact_rows += 1
        else:
            if pa is not None:
                amount_fp += 1
            if ga is not None:
                amount_fn += 1
            if ga is not None or pa is not None:
                amount_mismatches.append({"csv_line": idx, "gold_amount": str(ga) if ga is not None else None,
                                          "predicted_amount": str(pa) if pa is not None else None,
                                          "source_text": row.get("source_text", row.get("comment", ""))})

    op_metrics = {k: prf(v["tp"], v["fp"], v["fn"]) for k, v in sorted(op_counts.items())}
    tp = sum(v["tp"] for v in op_counts.values())
    fp = sum(v["fp"] for v in op_counts.values())
    fn = sum(v["fn"] for v in op_counts.values())
    macro_f1 = sum(float(v["f1"]) for v in op_metrics.values()) / len(op_metrics) if op_metrics else 0.0

    return {
        "reviewed_rows": len(reviewed),
        "operation_exact_set_match": {"correct": exact, "total": len(reviewed), "rate": div(exact, len(reviewed))},
        "operations_micro": prf(tp, fp, fn),
        "operations_macro_f1": macro_f1,
        "operations_by_type": op_metrics,
        "status_reviewed_rows": status_reviewed,
        "statuses_by_type": {k: prf(v["tp"], v["fp"], v["fn"]) for k, v in sorted(status_counts.items())},
        "amounts": {
            "gold_amount_rows": amount_gold_n,
            "predicted_amount_rows": amount_pred_n,
            "exact_matches": amount_tp,
            "precision": div(amount_tp, amount_pred_n),
            "recall": div(amount_tp, amount_gold_n),
            "f1": div(2 * div(amount_tp, amount_pred_n) * div(amount_tp, amount_gold_n),
                      div(amount_tp, amount_pred_n) + div(amount_tp, amount_gold_n)),
            "exact_match_rate_on_gold_rows": div(amount_tp, amount_gold_n),
            "false_positive_amounts": amount_fp,
            "missed_amounts": amount_fn,
        },
        "operation_mismatches": operation_mismatches,
        "amount_mismatches": amount_mismatches,
        "notes": ["Пустой gold_operation исключает строку из оценки; NONE означает проверенное отсутствие операции.",
                  "Пустой gold_amount означает, что эталонная сумма не указана; предсказанная сумма в такой строке считается ложным срабатыванием.",
                  "Для достоверных метрик gold-разметка должна быть независимой от предсказаний классификатора."],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Полная оценка операций, статусов и сумм по ручной разметке")
    parser.add_argument("--input", default="output/audit/review_queue.csv")
    parser.add_argument("--json", default="")
    parser.add_argument("--mismatches", default="")
    args = parser.parse_args()
    path = Path(args.input)
    if not path.exists():
        raise SystemExit(f"Файл не найден: {path}")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    try:
        result = evaluate(rows)
    except ValueError as exc:
        raise SystemExit(str(exc))

    print(f"Размечено строк: {result['reviewed_rows']}")
    exact = result["operation_exact_set_match"]
    print(f"Точное совпадение наборов операций: {exact['correct']}/{exact['total']} ({exact['rate']:.1%})")
    micro = result["operations_micro"]
    print(f"Операции micro: Precision {micro['precision']:.1%} | Recall {micro['recall']:.1%} | F1 {micro['f1']:.1%}")
    print(f"Операции macro F1: {result['operations_macro_f1']:.1%}")
    print("\nПо типам операций:")
    for name, m in result["operations_by_type"].items():
        print(f"{name:<14} P={m['precision']:.1%} R={m['recall']:.1%} F1={m['f1']:.1%} TP={m['tp']} FP={m['fp']} FN={m['fn']}")
    a = result["amounts"]
    print("\nСуммы:")
    print(f"Эталонных сумм: {a['gold_amount_rows']} | предсказано: {a['predicted_amount_rows']} | точных совпадений: {a['exact_matches']}")
    print(f"Precision={a['precision']:.1%} Recall={a['recall']:.1%} F1={a['f1']:.1%} | ложных сумм: {a['false_positive_amounts']} | пропусков: {a['missed_amounts']}")
    if args.json:
        out = Path(args.json); out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nJSON-отчёт: {out}")
    if args.mismatches:
        out = Path(args.mismatches); out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["kind", "csv_line", "gold", "predicted", "source_text"])
            writer.writeheader()
            for x in result["operation_mismatches"]:
                writer.writerow({"kind": "operation", "csv_line": x["csv_line"], "gold": "|".join(x["gold"]), "predicted": "|".join(x["predicted"]), "source_text": x["source_text"]})
            for x in result["amount_mismatches"]:
                writer.writerow({"kind": "amount", "csv_line": x["csv_line"], "gold": x["gold_amount"], "predicted": x["predicted_amount"], "source_text": x["source_text"]})
        print(f"Файл расхождений: {out}")

if __name__ == "__main__":
    main()
