"""Load the market dataset into the listings table. Safe to run on every start.

Run through `python -m app.seed_market` (reads DATABASE_URL and ML_DIR).

- ml/data/demo.csv  → source=synthetic, ids derived from the row, so reruns insert nothing new.
- ml/data/listings.csv (if present) → source=lalafo, one row per source_url.
Rows already in the table are kept; nothing is updated or deleted.
"""

import csv
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from sqlalchemy import select
from app.domain.entities import Listing
from app.domain.value_objects import Condition, ListingSource
from .models import ListingRow
from .repositories import to_row


def read(path: Path, source: ListingSource) -> list[Listing]:
    if not path.exists():
        return []
    items = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for i, row in enumerate(csv.DictReader(f)):
            url = (row.get("source_url") or "").strip()
            key = url if source == ListingSource.LALAFO else f"{path.name}#{i}:{row['title']}:{row['price']}"
            items.append(
                Listing(
                    category=row["category"],
                    brand=row["brand"],
                    condition=Condition(row["condition"]),
                    title=row["title"],
                    price=int(row["price"]),
                    description=(row.get("description") or ""),
                    id=uuid5(NAMESPACE_URL, f"lalafo-price-insight:{source.value}:{key}"),
                    model=row.get("model") or "",
                    storage_gb=row.get("storage_gb") or "",
                    source=source,
                    source_url=url,
                )
            )
    return items


def seed(sessions, data_dir: Path) -> dict[str, int]:
    inserted = {}
    for name, source in (("demo.csv", ListingSource.SYNTHETIC), ("listings.csv", ListingSource.LALAFO)):
        items = read(data_dir / name, source)
        with sessions.begin() as session:
            existing = set(session.scalars(select(ListingRow.id).where(ListingRow.source == source.value)))
            urls = set(
                session.scalars(select(ListingRow.source_url).where(ListingRow.source_url.is_not(None)))
            )
            new = [
                i for i in items
                if i.id not in existing and not (i.source_url and i.source_url in urls)
            ]
            session.add_all(to_row(i) for i in new)
        inserted[source.value] = len(new)
    return inserted
