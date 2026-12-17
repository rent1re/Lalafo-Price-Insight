from dataclasses import replace
from datetime import timezone
from threading import Lock
from sqlalchemy import func, select, update
from app.application.ports import VerificationRecord, VerificationStore
from .models import EmailVerificationRow


def _utc(at):
    return at.replace(tzinfo=timezone.utc) if at and at.tzinfo is None else at


def _record(row: EmailVerificationRow) -> VerificationRecord:
    return VerificationRecord(
        row.token_hash,
        row.user_id,
        _utc(row.created_at),
        _utc(row.expires_at),
        _utc(row.used_at),
    )


class SQLVerificationStore(VerificationStore):
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, record):
        with self.sessions.begin() as session:
            session.add(
                EmailVerificationRow(
                    token_hash=record.token_hash,
                    user_id=record.user_id,
                    created_at=record.created_at,
                    expires_at=record.expires_at,
                )
            )

    def get(self, token_hash):
        with self.sessions() as session:
            row = session.get(EmailVerificationRow, token_hash)
            return _record(row) if row else None

    def use(self, token_hash, at):
        # One UPDATE with "used_at IS NULL": two clicks at once cannot both succeed.
        with self.sessions.begin() as session:
            result = session.execute(
                update(EmailVerificationRow)
                .where(
                    EmailVerificationRow.token_hash == token_hash,
                    EmailVerificationRow.used_at.is_(None),
                )
                .values(used_at=at)
            )
            return result.rowcount == 1

    def sent_since(self, user_id, since):
        with self.sessions() as session:
            return session.scalar(
                select(func.count())
                .select_from(EmailVerificationRow)
                .where(
                    EmailVerificationRow.user_id == user_id,
                    EmailVerificationRow.created_at >= since,
                )
            )


class InMemoryVerificationStore(VerificationStore):
    def __init__(self):
        self.items: dict[str, VerificationRecord] = {}
        self.lock = Lock()

    def add(self, record):
        with self.lock:
            self.items[record.token_hash] = record

    def get(self, token_hash):
        return self.items.get(token_hash)

    def use(self, token_hash, at):
        with self.lock:
            record = self.items.get(token_hash)
            if record is None or record.used_at is not None:
                return False
            self.items[token_hash] = replace(record, used_at=at)
            return True

    def sent_since(self, user_id, since):
        return sum(
            r.user_id == user_id and r.created_at >= since
            for r in list(self.items.values())
        )
