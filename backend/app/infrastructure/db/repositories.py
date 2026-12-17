from sqlalchemy import select, delete, or_, func
from app.application.dto import FeedFilter, FeedSort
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

    def with_photos(self, photo_urls):
        if not photo_urls:
            return []
        with self.sessions() as session:
            stmt = select(Row).where(
                Row.source == ListingSource.USER.value, Row.photo_url.in_(photo_urls)
            )
            return [_listing(r) for r in session.scalars(stmt)]

    def count_by_owner(self, owner_id):
        with self.sessions() as session:
            return session.scalar(
                select(func.count()).select_from(Row).where(Row.owner_id == owner_id)
            )

    def list(self, category, q, limit, offset, owner_id=None, feed=None):
        feed = feed or FeedFilter()
        stmt = select(Row).where(Row.source == ListingSource.USER.value)
        if feed.condition:
            stmt = stmt.where(Row.condition == feed.condition.value)
        if feed.price_min is not None:
            stmt = stmt.where(Row.price >= feed.price_min)
        if feed.price_max is not None:
            stmt = stmt.where(Row.price <= feed.price_max)
        if owner_id is not None:
            stmt = stmt.where(Row.owner_id == owner_id)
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
        by_price = {FeedSort.CHEAP: (Row.price,), FeedSort.EXPENSIVE: (Row.price.desc(),)}
        order = (*by_price.get(feed.sort, ()), Row.created_at.desc(), Row.id)
        stmt = stmt.order_by(*order).limit(limit).offset(offset)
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
