import argparse
from pathlib import Path

from classifier import classify_all, export_csv, export_json


EXAMPLES = [
    "В день операции ВЗЯТЬ ОПЛАТУ 1150250",
    "Есть аванс 15000",
    "Внесение аванса наличка 613200",
    "Не оплатил долг 34000",
    "Вернуть только 11 тыс",
    "Оплата получена 50000. Остаток долга 20000.",
    "Оплата 274050 за лечение со скидкой",
    "Списать с аванса",
    "Прием без оплаты",
    "Скидка 20% на гигиену",
    "Должна внести 100к аванс на коронки",
    "Сказать о доплате 1250",
]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Демонстрация финансового классификатора"
    )
    parser.add_argument(
        "--export",
        action="store_true",
        help="Сохранить демонстрационные результаты в JSON и CSV",
    )
    args = parser.parse_args()

    all_events = []

    for index, comment in enumerate(EXAMPLES, start=1):
        events = classify_all(
            comment,
            source_file="demo.xlsx",
            visit_id=str(index),
            sheet_name="Лист1",
            cell=f"B{index + 8}",
        )

        print("=" * 90)
        print(f"Комментарий: {comment}")

        if not events:
            print("Финансовые события не найдены")
            continue

        for event in events:
            print(event.to_dict())
            all_events.append(event)

    print("=" * 90)
    print(f"Всего найдено событий: {len(all_events)}")
    print(
        "Требуют ручной проверки:",
        sum(event.manual_review for event in all_events),
    )

    if args.export:
        output_dir = Path("output") / "examples"
        export_json(all_events, output_dir / "results.json")
        export_csv(all_events, output_dir / "results.csv")
        print(f"Файлы сохранены: {output_dir.resolve()}")


if __name__ == "__main__":
    main()
