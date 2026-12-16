from dataclasses import replace
from datetime import datetime, timezone
from threading import Lock
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from app.application.ports import EmailTaken, UserRepository
from app.domain.entities import NotificationPreferences, User
from .models import UserRow


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _user(row: UserRow) -> User:
    return User(
        email=row.email,
        password_hash=row.password_hash,
        id=row.id,
        avatar_url=row.avatar_url or "",
        email_verified_at=_as_utc(row.email_verified_at),
        created_at=_as_utc(row.created_at) or datetime.now(timezone.utc),
        preferences=NotificationPreferences(
            notify_below_market=bool(row.notify_below_market),
            notify_overpriced=bool(row.notify_overpriced),
            notify_email_verified=bool(row.notify_email_verified),
            saved_category=row.saved_category or "",
        ),
    )


class SQLUserRepository(UserRepository):
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, user: User) -> User:
        try:
            with self.sessions.begin() as session:
                session.add(
                    UserRow(
                        id=user.id,
                        email=user.email,
                        password_hash=user.password_hash,
                        avatar_url=user.avatar_url,
                        email_verified_at=user.email_verified_at,
                        notify_below_market=user.preferences.notify_below_market,
                        notify_overpriced=user.preferences.notify_overpriced,
                        notify_email_verified=user.preferences.notify_email_verified,
                        saved_category=user.preferences.saved_category,
                        created_at=user.created_at,
                    )
                )
        except IntegrityError:
            raise EmailTaken(user.email) from None
        return user

    def by_email(self, email: str) -> User | None:
        with self.sessions() as session:
            row = session.scalar(select(UserRow).where(UserRow.email == email))
            return _user(row) if row else None

    def get(self, id) -> User | None:
        with self.sessions() as session:
            row = session.get(UserRow, id)
            return _user(row) if row else None

    def update_avatar(self, user_id, avatar_url: str) -> User | None:
        with self.sessions.begin() as session:
            session.execute(
                update(UserRow).where(UserRow.id == user_id).values(avatar_url=avatar_url)
            )
            row = session.get(UserRow, user_id)
            return _user(row) if row else None

    def mark_verified(self, user_id, verified_at: datetime) -> User | None:
        with self.sessions.begin() as session:
            session.execute(
                update(UserRow)
                .where(UserRow.id == user_id)
                .values(email_verified_at=verified_at)
            )
            row = session.get(UserRow, user_id)
            return _user(row) if row else None

    def update_preferences(
        self, user_id, preferences: NotificationPreferences
    ) -> User | None:
        with self.sessions.begin() as session:
            session.execute(
                update(UserRow)
                .where(UserRow.id == user_id)
                .values(
                    notify_below_market=preferences.notify_below_market,
                    notify_overpriced=preferences.notify_overpriced,
                    notify_email_verified=preferences.notify_email_verified,
                    saved_category=preferences.saved_category,
                )
            )
            row = session.get(UserRow, user_id)
            return _user(row) if row else None

    def list_all(self) -> list[User]:
        with self.sessions() as session:
            return [_user(r) for r in session.scalars(select(UserRow))]


class InMemoryUserRepository(UserRepository):
    def __init__(self):
        self.items: dict = {}
        self.lock = Lock()

    def add(self, user: User) -> User:
        with self.lock:
            if any(u.email == user.email for u in self.items.values()):
                raise EmailTaken(user.email)
            self.items[user.id] = user
        return user

    def by_email(self, email: str) -> User | None:
        with self.lock:
            return next((u for u in self.items.values() if u.email == email), None)

    def get(self, id) -> User | None:
        with self.lock:
            return self.items.get(id)

    def update_avatar(self, user_id, avatar_url: str) -> User | None:
        with self.lock:
            user = self.items.get(user_id)
            if user is None:
                return None
            updated = replace(user, avatar_url=avatar_url)
            self.items[user_id] = updated
            return updated

    def mark_verified(self, user_id, verified_at: datetime) -> User | None:
        with self.lock:
            user = self.items.get(user_id)
            if user is None:
                return None
            updated = replace(user, email_verified_at=verified_at)
            self.items[user_id] = updated
            return updated

    def update_preferences(
        self, user_id, preferences: NotificationPreferences
    ) -> User | None:
        with self.lock:
            user = self.items.get(user_id)
            if user is None:
                return None
            updated = replace(user, preferences=preferences)
            self.items[user_id] = updated
            return updated

    def list_all(self) -> list[User]:
        with self.lock:
            return list(self.items.values())
