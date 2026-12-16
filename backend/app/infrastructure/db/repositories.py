from dataclasses import asdict
from sqlalchemy import select, delete, or_, func
from app.application.ports import ListingRepository
from app.domain.entities import Listing
from app.domain.value_objects import Condition
from .models import ListingRow as Row


def _listing(r: Row) -> Listing:
    return Listing(
        r.category,
        r.brand,
        Condition(r.condition),
        r.title,
        r.price,
        r.description,
        r.id,
        r.owner_id,
    )


class SQLListingRepository(ListingRepository):
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, listing):
        with self.sessions.begin() as session:
            session.add(Row(**asdict(listing)))
        return listing

    def get(self, id):
        with self.sessions() as session:
            row = session.get(Row, id)
            return _listing(row) if row else None

    def delete(self, id):
        with self.sessions.begin() as session:
            return session.execute(delete(Row).where(Row.id == id)).rowcount > 0

    def list(self, category, q, limit, offset):
        stmt = select(Row)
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
