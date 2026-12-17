"""Clean collected listings: drop reposts and price outliers before validation.

Usage (from the repository root):
    python ml/clean_listings.py ml/data/raw/lalafo.csv --out ml/data/raw/lalafo.clean.csv

Rules, in order, each counted in the report:
0. the title still names the row's model and condition by the current rules (rows collected before a
   matcher fix, such as «Pixel 9 Pro XL» read as «Pixel 9 Pro», are dropped);
0b. not cheaper than FLOOR of the catalog's used reference for the model (lowest storage): a price
   far below it is a replica, an accessory or a placeholder price («AirPods Pro 2» for 700 som,
   an iPhone for 2 000), whichever condition the title claims. Broken items are exempt;
1. one row per link;
2. reposts: the same model, storage, condition, title and price under another link count once;
3. outliers by the median of the same model, storage and condition (at least 3 rows):
   a price below half or above double it is dropped (a box for 400 som, a typo with an extra zero);
   smaller groups are checked against the same model and storage in any condition (at least 3 rows),
   with wider bounds, a quarter to three times.
"""

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

import collect_lalafo

COLUMNS = [
    "source_url", "collected_at", "category", "brand", "model",
    "storage_gb", "condition", "title", "description", "price",
]
FLOOR = 0.3
TIGHT = (0.5, 2.0)
WIDE = (0.25, 3.0)
MIN_GROUP = 3


def reference_prices(catalog_rows: list[dict]) -> dict:
    """(category, brand, model) -> the lowest used reference price in the catalog."""
    out = {}
    for row in catalog_rows:
        key = (row["category"], row["brand"], row["model"])
        out[key] = min(out.get(key, int(row["used"])), int(row["used"]))
    return out


def clean(rows: list[dict], match=None, reference=None, condition=None) -> tuple[list[dict], dict]:
    """match(title) -> (category, brand, model) or None; omitted, models are not re-checked.
    condition(title) -> condition or None; omitted, conditions are not re-checked.
    reference: reference_prices(); omitted, there is no price floor."""
    report = dict(read=len(rows), mismatch=0, too_cheap=0, same_link=0, reposts=0, outliers=0)
    unique, links, posts = [], set(), set()
    for row in rows:
        key = (row["category"], row["brand"], row["model"])
        if (match and match(row["title"]) != key) or (
            condition and condition(row["title"]) != row["condition"]
        ):
            report["mismatch"] += 1
            continue
        if reference and key in reference and row["condition"] != "broken" and (
            int(row["price"]) < FLOOR * reference[key]
        ):
            report["too_cheap"] += 1
            continue
        if row["source_url"] in links:
            report["same_link"] += 1
            continue
        links.add(row["source_url"])
        post = (row["model"], row["storage_gb"], row["condition"],
                " ".join(row["title"].casefold().split()), row["price"])
        if post in posts:
            report["reposts"] += 1
            continue
        posts.add(post)
        unique.append(row)

    exact, loose = defaultdict(list), defaultdict(list)
    for row in unique:
        price = int(row["price"])
        exact[row["category"], row["brand"], row["model"], row["storage_gb"], row["condition"]].append(price)
        loose[row["category"], row["brand"], row["model"], row["storage_gb"]].append(price)

    kept = []
    for row in unique:
        price = int(row["price"])
        group = exact[row["category"], row["brand"], row["model"], row["storage_gb"], row["condition"]]
        wide = loose[row["category"], row["brand"], row["model"], row["storage_gb"]]
        if len(group) >= MIN_GROUP:
            low, high = TIGHT
            mid = median(group)
        elif len(wide) >= MIN_GROUP:
            low, high = WIDE
            mid = median(wide)
        else:
            kept.append(row)
            continue
        if low * mid <= price <= high * mid:
            kept.append(row)
        else:
            report["outliers"] += 1
    report["kept"] = len(kept)
    return kept, report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    with args.path.open(encoding="utf-8-sig", newline="") as source:
        rows = [{c: (r.get(c) or "").strip() for c in COLUMNS} for r in csv.DictReader(source)]
    catalog = collect_lalafo.Catalog()
    kept, report = clean(rows, catalog.match, reference_prices(catalog.rows), collect_lalafo.condition_of)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, COLUMNS)
        writer.writeheader()
        writer.writerows(kept)
    print(
        f"Прочитано {report['read']}: модель или состояние не совпали с заголовком {report['mismatch']}, "
        f"дешевле {FLOOR:.0%} ориентира {report['too_cheap']}, повтор ссылки {report['same_link']}, "
        f"перевыставлено {report['reposts']}, выбросов {report['outliers']}, осталось {report['kept']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
