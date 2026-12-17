from dataclasses import replace
from datetime import timezone
from threading import Lock
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from app.application.ports import EmailTaken, UserRepository
from app.domain.entities import VIA_EMAIL, VIA_MIGRATION, User
from .models import UserRow


def _user(row: UserRow) -> User:
    return User(
        row.email,
        row.password_hash,
        row.id,
        display_name=row.display_name,
        city=row.city,
        about=row.about,
        created_at=row.created_at,
        avatar_url=row.avatar_url,
        email_verified_at=_utc(row.email_verified_at),
        email_verified_via=row.email_verified_via or "",
    )


def _utc(at):
    # SQLite returns naive datetimes; they were stored in UTC.
    return at.replace(tzinfo=timezone.utc) if at and at.tzinfo is None else at


class SQLUserRepository(UserRepository):
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, user):
        try:
            with self.sessions.begin() as session:
                session.add(
                    UserRow(
                        id=user.id,
                        email=user.email,
                        password_hash=user.password_hash,
                        display_name=user.display_name,
                        city=user.city,
                        about=user.about,
                        created_at=user.created_at,
                        avatar_url=user.avatar_url,
                        email_verified_at=user.email_verified_at,
                        email_verified_via=user.email_verified_via or None,
                    )
                )
        except IntegrityError:
            raise EmailTaken(user.email) from None
        return user

    def by_email(self, email):
        with self.sessions() as session:
            row = session.scalar(select(UserRow).where(UserRow.email == email))
            return _user(row) if row else None

    def get(self, id):
        with self.sessions() as session:
            row = session.get(UserRow, id)
            return _user(row) if row else None

    def get_many(self, ids):
        with self.sessions() as session:
            rows = session.scalars(select(UserRow).where(UserRow.id.in_(ids)))
            return {row.id: _user(row) for row in rows}

    def mark_verified(self, id, at):
        with self.sessions.begin() as session:
            row = session.get(UserRow, id)
            if row is None:
                return None
            if row.email_verified_at is None:
                row.email_verified_at = at
            row.email_verified_via = VIA_EMAIL
            return _user(row)

    def verified_by_migration(self):
        with self.sessions() as session:
            stmt = (
                select(UserRow)
                .where(UserRow.email_verified_via == VIA_MIGRATION)
                .order_by(UserRow.created_at)
            )
            return [_user(r) for r in session.scalars(stmt)]

    def set_verification(self, id, at, via):
        with self.sessions.begin() as session:
            session.execute(
                update(UserRow)
                .where(UserRow.id == id)
                .values(email_verified_at=at, email_verified_via=via or None)
            )

    def update_profile(self, user):
        with self.sessions.begin() as session:
            row = session.get(UserRow, user.id)
            row.display_name, row.city, row.about = user.display_name, user.city, user.about
            row.avatar_url = user.avatar_url
            return _user(row)


class InMemoryUserRepository(UserRepository):
    def __init__(self):
        self.items: dict = {}
        self.lock = Lock()

    def add(self, user):
        with self.lock:
            if any(u.email == user.email for u in self.items.values()):
                raise EmailTaken(user.email)
            self.items[user.id] = user
        return user

    def by_email(self, email):
        with self.lock:
            return next((u for u in self.items.values() if u.email == email), None)

    def get(self, id):
        with self.lock:
            return self.items.get(id)

    def get_many(self, ids):
        with self.lock:
            return {i: self.items[i] for i in ids if i in self.items}

    def mark_verified(self, id, at):
        with self.lock:
            stored = self.items.get(id)
            if stored is None:
                return None
            self.items[id] = replace(
                stored,
                email_verified_at=stored.email_verified_at or at,
                email_verified_via=VIA_EMAIL,
            )
            return self.items[id]

    def verified_by_migration(self):
        with self.lock:
            return [u for u in self.items.values() if u.email_verified_via == VIA_MIGRATION]

    def set_verification(self, id, at, via):
        with self.lock:
            if id in self.items:
                self.items[id] = replace(
                    self.items[id], email_verified_at=at, email_verified_via=via
                )

    def update_profile(self, user):
        with self.lock:
            stored = self.items[user.id]
            self.items[user.id] = replace(
                stored,
                display_name=user.display_name,
                city=user.city,
                about=user.about,
                avatar_url=user.avatar_url,
            )
            return self.items[user.id]
