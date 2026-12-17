"""Check a hand-collected sample of real listings before training or evaluation.

Usage (from the repository root):
    python ml/validate_dataset.py ml/data/raw/sample.csv
    python ml/validate_dataset.py ml/data/raw/sample.csv --out ml/data/listings.csv

Rows are collected by hand: every row must link to the listing it came from.
The script prints every problem with its line number and exits with code 1 if any row fails.
With --out it writes only the valid rows (a repeated source_url counts as an error) in the template column order.
"""

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

COLUMNS = [
    "source_url",
    "collected_at",
    "category",
    "brand",
    "model",
    "storage_gb",
    "condition",
    "title",
    "description",
    "price",
]
# Must match StaticCategories in backend/app/infrastructure/db/seed.py.
CATEGORIES = {
    "Смартфоны", "Ноутбуки", "Наушники", "Планшеты", "Смарт-часы", "Игровые приставки",
    "Шины", "Велосипеды", "Детские коляски",
}
CONDITIONS = {"new", "like_new", "used", "broken"}
STORAGE = {"", "64", "128", "256", "512", "1024"}
MAX_PRICE = 10**12


def check_row(row: dict) -> list[str]:
    errors = []
    url = row["source_url"].strip()
    if not url.startswith(("https://", "http://")):
        errors.append("source_url должен быть ссылкой http(s) на объявление")
    try:
        date.fromisoformat(row["collected_at"].strip())
    except ValueError:
        errors.append("collected_at должен быть датой ГГГГ-ММ-ДД")
    if row["category"].strip() not in CATEGORIES:
        errors.append(f"category не из справочника {sorted(CATEGORIES)}")
    for key in ("brand", "title"):
        if not row[key].strip():
            errors.append(f"{key} пустой")
    if row["condition"].strip() not in CONDITIONS:
        errors.append(f"condition должен быть одним из {sorted(CONDITIONS)}")
    if row["storage_gb"].strip() not in STORAGE:
        errors.append(f"storage_gb должен быть пустым или одним из {sorted(STORAGE - {''})}")
    price = row["price"].strip()
    if not price.isdigit() or not 0 < int(price) <= MAX_PRICE:
        errors.append("price должен быть целым числом сомов больше нуля")
    return errors


def validate(path: Path) -> tuple[list[dict], list[str]]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            return [], [f"нет колонок: {', '.join(missing)}"]
        rows, errors, seen_urls = [], [], {}
        for line, row in enumerate(reader, start=2):
            row = {c: (row[c] or "").strip() for c in COLUMNS}
            problems = check_row(row)
            url = row["source_url"]
            if url in seen_urls:
                problems.append(f"source_url повторяет строку {seen_urls[url]}")
            else:
                seen_urls[url] = line
            if problems:
                errors += [f"строка {line}: {p}" for p in problems]
            else:
                rows.append(row)
    if not rows and not errors:
        errors.append("в файле нет строк")
    return rows, errors


def write(rows: list[dict], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path)
    parser.add_argument("--out", type=Path, help="куда записать проверенные строки")
    args = parser.parse_args(argv)
    rows, errors = validate(args.path)
    for error in errors:
        print(error)
    by_category = {}
    for row in rows:
        by_category[row["category"]] = by_category.get(row["category"], 0) + 1
    print(f"Годных строк: {len(rows)}, ошибок: {len(errors)}. По категориям: {by_category}")
    if args.out and rows:
        write(rows, args.out)
        print(f"Записано в {args.out}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
