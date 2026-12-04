import argparse
import csv
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

try:
    import xlrd
except ImportError as exc:
    raise SystemExit(
        "Не установлен xlrd. Выполните: python -m pip install xlrd==2.0.1"
    ) from exc

from classifier import classify_all, split_into_parts


FINANCIAL_CANDIDATE_PATTERN = re.compile(
    r"оплат|плат[её]ж|аванс|предоплат|долг|задолж|остаток|"
    r"вернут|возврат|рассроч|скидк|списан|списать|сч[её]т|"
    r"налич|перевод|деньг|руб|₽|касс|эквайр|терминал|доплат",
    re.IGNORECASE,
)

OUTPUT_FIELDS = [
    "source_file",
    "visit_id",
    "sheet_name",
    "cell",
    "comment_fragment",
    "predicted_operations",
    "predicted_statuses",
    "predicted_amount",
    "manual_review",
    "review_reason",
    "gold_operation",
    "gold_status",
    "gold_amount",
    "review_notes",
]


def read_comment(path: Path) -> tuple[str, str]:
    """Read comment from B9 of the first worksheet."""
    book = xlrd.open_workbook(str(path), on_demand=True)
    try:
        sheet = book.sheet_by_index(0)
        comment = ""
        if sheet.nrows > 8 and sheet.ncols > 1:
            value = sheet.cell_value(8, 1)
            comment = str(value).strip() if value is not None else ""

        visit_id = ""
        if sheet.nrows > 0 and sheet.ncols > 1:
            visit_id = str(sheet.cell_value(0, 1)).strip()

        if not visit_id:
            match = re.search(r"(\d+)", path.stem)
            visit_id = match.group(1) if match else ""

        return comment, visit_id
    finally:
        book.release_resources()


def build_review_rows(
    source_file: str,
    visit_id: str,
    comment: str,
) -> tuple[list[dict], list]:
    """Build one review row per distinct comment fragment."""
    grouped = defaultdict(list)

    for event in classify_all(
        comment,
        source_file=source_file,
        visit_id=visit_id,
        sheet_name="Лист1",
        cell="B9",
    ):
        grouped[event.source_text].append(event)

    rows = []

    for fragment, events in grouped.items():
        operations = sorted({event.operation_type for event in events})
        statuses = sorted({event.status for event in events})

        amounts = {
            str(event.amount)
            for event in events
            if event.amount is not None
        }
        amount = next(iter(amounts)) if len(amounts) == 1 and len(events) == 1 else ""

        rows.append({
            "source_file": source_file,
            "visit_id": visit_id,
            "sheet_name": "Лист1",
            "cell": "B9",
            "comment_fragment": fragment,
            "predicted_operations": "|".join(operations),
            "predicted_statuses": "|".join(statuses),
            "predicted_amount": amount,
            "manual_review": any(event.manual_review for event in events),
            "review_reason": " | ".join(sorted({
                event.review_reason
                for event in events
                if event.review_reason
            })),
            "gold_operation": "",
            "gold_status": "",
            "gold_amount": "",
            "review_notes": "",
        })

    # Keep unmatched financial fragments even if another fragment in the
    # same visit was successfully classified.
    unmatched = []
    classified_fragments = set(grouped)

    for fragment in split_into_parts(comment):
        if (
            fragment not in classified_fragments
            and FINANCIAL_CANDIDATE_PATTERN.search(fragment)
        ):
            unmatched.append({
                "source_file": source_file,
                "visit_id": visit_id,
                "sheet_name": "Лист1",
                "cell": "B9",
                "comment_fragment": fragment,
                "predicted_operations": "NONE",
                "predicted_statuses": "",
                "predicted_amount": "",
                "manual_review": True,
                "review_reason": "Финансовое ключевое слово найдено, операция не распознана",
                "gold_operation": "",
                "gold_status": "",
                "gold_amount": "",
                "review_notes": "",
            })

    return rows, unmatched



def stratified_sample(rows: list[dict], sample_size: int, seed: int) -> list[dict]:
    """Create a deterministic sample balanced by predicted operation."""
    if sample_size <= 0 or not rows:
        return []
    if sample_size >= len(rows):
        return list(rows)

    groups = defaultdict(list)
    for row in rows:
        labels = (row.get("predicted_operations") or "NONE").split("|")
        key = labels[0] if labels else "NONE"
        groups[key].append(row)

    rng = random.Random(seed)
    total = len(rows)
    quotas = {}
    fractions = {}

    for key, group in groups.items():
        exact = sample_size * len(group) / total
        quotas[key] = min(len(group), int(exact))
        fractions[key] = exact - int(exact)

    # Ensure every class is represented when the requested sample permits it.
    if sample_size >= len(groups):
        for key in groups:
            if quotas[key] == 0:
                quotas[key] = 1

    remaining = sample_size - sum(quotas.values())
    for key in sorted(groups, key=lambda item: fractions[item], reverse=True):
        if remaining <= 0:
            break
        capacity = len(groups[key]) - quotas[key]
        take = min(capacity, remaining)
        quotas[key] += take
        remaining -= take

    sampled = []
    for key, group in groups.items():
        sampled.extend(rng.sample(group, quotas[key]))

    rng.shuffle(sampled)
    return sampled[:sample_size]

def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Локальный аудит финансовых комментариев из Excel .xls"
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Папка с извлеченными Excel-файлами визитов",
    )
    parser.add_argument(
        "--output",
        default="output/audit",
        help="Папка для отчета и очереди ручной проверки",
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=200,
        help="Размер стратифицированной выборки для первичной ручной разметки",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Seed для воспроизводимой выборки",
    )
    args = parser.parse_args()

    input_dir = Path(args.input)
    output_dir = Path(args.output)

    if not input_dir.exists():
        raise SystemExit(f"Папка не найдена: {input_dir}")

    files = sorted(input_dir.rglob("*.xls"))
    if not files:
        raise SystemExit(f"В папке не найдены .xls файлы: {input_dir}")

    review_rows = []
    unmatched_rows = []
    files_scanned = 0
    comments_nonempty = 0
    events_total = 0
    events_manual = 0
    by_operation = Counter()

    for index, path in enumerate(files, start=1):
        try:
            comment, visit_id = read_comment(path)
        except Exception as exc:
            print(f"[WARN] Не удалось прочитать {path.name}: {exc}")
            continue

        files_scanned += 1
        if not comment:
            continue

        comments_nonempty += 1
        rows, unmatched = build_review_rows(path.name, visit_id, comment)
        review_rows.extend(rows)
        unmatched_rows.extend(unmatched)

        for row in rows:
            operations = [
                value for value in row["predicted_operations"].split("|")
                if value and value != "NONE"
            ]
            events_total += len(operations)
            by_operation.update(operations)
            if row["manual_review"]:
                events_manual += len(operations)

        if index % 500 == 0:
            print(f"Обработано файлов: {index}/{len(files)}")

    output_dir.mkdir(parents=True, exist_ok=True)

    write_csv(output_dir / "review_queue.csv", review_rows)
    write_csv(output_dir / "review_sample.csv", stratified_sample(review_rows + unmatched_rows, args.sample_size, args.seed))
    write_csv(output_dir / "unmatched_candidates.csv", unmatched_rows)

    summary = {
        "files_found": len(files),
        "files_scanned": files_scanned,
        "comments_nonempty": comments_nonempty,
        "review_rows": len(review_rows),
        "review_sample_rows": min(args.sample_size, len(review_rows) + len(unmatched_rows)),
        "unmatched_candidate_rows": len(unmatched_rows),
        "predicted_events": events_total,
        "events_marked_for_manual_review": events_manual,
        "events_by_operation": dict(by_operation),
        "notes": [
            "Результат классификатора не является подтверждением движения денег.",
            "Поля gold_* предназначены для ручной разметки.",
            "Точность, полнота и F1 не рассчитываются до заполнения gold_operation.",
            "Файл review_queue.csv содержит текст комментариев; храните его локально и ограничьте доступ.",
        ],
    }

    with (output_dir / "summary.json").open("w", encoding="utf-8") as file:
        json.dump(summary, file, ensure_ascii=False, indent=2)

    print("\nАудит завершен.")
    print(f"Файлов обработано: {files_scanned}")
    print(f"Непустых комментариев: {comments_nonempty}")
    print(f"Строк в очереди проверки: {len(review_rows)}")
    print(f"Нераспознанных кандидатов: {len(unmatched_rows)}")
    print(f"Событий: {events_total}")
    print(f"Результаты: {output_dir.resolve()}")
    print(
        "\nВнимание: review_queue.csv может содержать персональные "
        "и медицинские сведения из комментариев. Не отправляйте его "
        "в сторонние сервисы."
    )


if __name__ == "__main__":
    main()
