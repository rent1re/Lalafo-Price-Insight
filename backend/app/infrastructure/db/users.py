from dataclasses import replace
from threading import Lock
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.application.ports import EmailTaken, UserRepository
from app.domain.entities import User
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
    )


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
