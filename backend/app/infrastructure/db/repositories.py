from sqlalchemy import select, delete, or_, func
from app.application.ports import ListingRepository, MarketDataRepository
from app.domain.entities import Listing
from app.domain.value_objects import Condition, ListingSource
from .models import ListingRow as Row

MARKET_COLUMNS = (
    "category",
    "brand",
    "model",
    "storage_gb",
    "condition",
    "title",
    "description",
    "price",
    "source_url",
)


def to_row(listing: Listing) -> Row:
    return Row(
        id=listing.id,
        category=listing.category,
        brand=listing.brand,
        model=listing.model,
        storage_gb=listing.storage_gb,
        condition=listing.condition.value,
        title=listing.title,
        description=listing.description,
        price=listing.price,
        source=listing.source.value,
        source_url=listing.source_url or None,
        photo_url=listing.photo_url,
        owner_id=listing.owner_id,
    )


def _listing(r: Row) -> Listing:
    return Listing(
        category=r.category,
        brand=r.brand,
        condition=Condition(r.condition),
        title=r.title,
        price=r.price,
        description=r.description,
        id=r.id,
        owner_id=r.owner_id,
        model=r.model,
        storage_gb=r.storage_gb,
        source=ListingSource(r.source),
        source_url=r.source_url or "",
        photo_url=r.photo_url or "",
    )


class SQLListingRepository(ListingRepository):
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, listing):
        with self.sessions.begin() as session:
            session.add(to_row(listing))
        return listing

    def get(self, id):
        with self.sessions() as session:
            row = session.get(Row, id)
            return _listing(row) if row else None

    def delete(self, id):
        with self.sessions.begin() as session:
            return session.execute(delete(Row).where(Row.id == id)).rowcount > 0

    def list(self, category, q, limit, offset):
        stmt = select(Row).where(Row.source == ListingSource.USER.value)
        if category:
            stmt = stmt.where(Row.category == category)
        if q:
            stmt = stmt.where(
                or_(
                    *(
                        func.lower(col).contains(q.lower(), autoescape=True)
                        for col in (Row.title, Row.brand, Row.description)
                    )
                )
            )
        stmt = stmt.order_by(Row.created_at.desc(), Row.id).limit(limit).offset(offset)
        with self.sessions() as session:
            return [_listing(r) for r in session.scalars(stmt)]


class SQLMarketData(MarketDataRepository):
    def __init__(self, sessions):
        self.sessions = sessions

    def count(self, source):
        with self.sessions() as session:
            return session.scalar(
                select(func.count()).select_from(Row).where(Row.source == source.value)
            )

    def rows(self, source):
        if source == ListingSource.USER:
            raise ValueError("User listings are not market data")
        columns = [getattr(Row, c) for c in MARKET_COLUMNS]
        with self.sessions() as session:
            result = session.execute(select(*columns).where(Row.source == source.value))
            return [dict(zip(MARKET_COLUMNS, r)) for r in result]

    def upsert_rows(self, rows: list[dict]) -> int:
        if not rows:
            return 0
        from uuid import NAMESPACE_URL, uuid5

        changed = 0
        with self.sessions.begin() as session:
            urls = [r["source_url"] for r in rows if r.get("source_url")]
            existing = {
                row.source_url: row
                for row in session.scalars(select(Row).where(Row.source_url.in_(urls)))
            }
            for item in rows:
                url = item.get("source_url") or ""
                if not url:
                    continue
                price = int(item["price"])
                if price <= 0:
                    continue
                if url in existing:
                    row = existing[url]
                    if row.price != price or row.title != item["title"]:
                        row.price = price
                        row.title = item["title"]
                        row.model = item.get("model") or ""
                        row.storage_gb = item.get("storage_gb") or ""
                        row.condition = item["condition"]
                        changed += 1
                else:
                    session.add(
                        Row(
                            id=uuid5(NAMESPACE_URL, f"lalafo-price-insight:lalafo:{url}"),
                            category=item["category"],
                            brand=item["brand"],
                            model=item.get("model") or "",
                            storage_gb=item.get("storage_gb") or "",
                            condition=item["condition"],
                            title=item["title"],
                            description=item.get("description") or "",
                            price=price,
                            source=ListingSource.LALAFO.value,
                            source_url=url,
                            photo_url="",
                            owner_id=None,
                        )
                    )
                    changed += 1
        return changed
