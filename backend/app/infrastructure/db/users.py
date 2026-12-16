from threading import Lock
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.application.ports import EmailTaken, UserRepository
from app.domain.entities import User
from .models import UserRow


def _user(row: UserRow) -> User:
    return User(row.email, row.password_hash, row.id)


class SQLUserRepository(UserRepository):
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, user):
        try:
            with self.sessions.begin() as session:
                session.add(UserRow(id=user.id, email=user.email, password_hash=user.password_hash))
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
