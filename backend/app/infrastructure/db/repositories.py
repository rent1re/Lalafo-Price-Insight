from sqlalchemy import select, delete, or_, func
from app.application.ports import ListingRepository, MarketDataRepository
from app.domain.entities import Listing
from app.domain.value_objects import Condition, ListingSource
from .models import ListingRow as Row, UserRow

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


def _listing(r: Row, avatar_url: str | None = None) -> Listing:
    is_user = r.source == ListingSource.USER.value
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
        owner_avatar_url=(avatar_url or "") if is_user else "",
    )


class SQLListingRepository(ListingRepository):
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, listing):
        with self.sessions.begin() as session:
            session.add(to_row(listing))
        return listing

    def get(self, id):
        stmt = (
            select(Row, UserRow.avatar_url)
            .outerjoin(UserRow, Row.owner_id == UserRow.id)
            .where(Row.id == id)
        )
        with self.sessions() as session:
            row = session.execute(stmt).first()
            return _listing(*row) if row else None

    def delete(self, id):
        with self.sessions.begin() as session:
            return session.execute(delete(Row).where(Row.id == id)).rowcount > 0

    def list(self, category, q, limit, offset):
        stmt = (
            select(Row, UserRow.avatar_url)
            .outerjoin(UserRow, Row.owner_id == UserRow.id)
            .where(Row.source == ListingSource.USER.value)
        )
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
            return [_listing(*r) for r in session.execute(stmt)]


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
