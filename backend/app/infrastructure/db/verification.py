from dataclasses import replace
from datetime import datetime, timezone
from threading import Lock
from sqlalchemy import delete, func, select, update
from app.application.ports import VerificationCodeRepository
from app.domain.entities import EmailVerificationCode
from .models import EmailVerificationCodeRow


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _to_entity(row: EmailVerificationCodeRow) -> EmailVerificationCode:
    return EmailVerificationCode(
        id=row.id,
        user_id=row.user_id,
        code_hash=row.code_hash,
        expires_at=_as_utc(row.expires_at),
        attempts=row.attempts,
        created_at=_as_utc(row.created_at),
    )


class SQLVerificationCodeRepository(VerificationCodeRepository):
    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, code: EmailVerificationCode) -> EmailVerificationCode:
        with self.sessions.begin() as session:
            session.add(
                EmailVerificationCodeRow(
                    id=code.id,
                    user_id=code.user_id,
                    code_hash=code.code_hash,
                    expires_at=code.expires_at,
                    attempts=code.attempts,
                    created_at=code.created_at,
                )
            )
        return code

    def latest_for_user(self, user_id) -> EmailVerificationCode | None:
        stmt = (
            select(EmailVerificationCodeRow)
            .where(EmailVerificationCodeRow.user_id == user_id)
            .order_by(EmailVerificationCodeRow.created_at.desc(), EmailVerificationCodeRow.id)
            .limit(1)
        )
        with self.sessions() as session:
            row = session.scalar(stmt)
            return _to_entity(row) if row else None

    def count_since(self, user_id, since: datetime) -> int:
        stmt = (
            select(func.count())
            .select_from(EmailVerificationCodeRow)
            .where(
                EmailVerificationCodeRow.user_id == user_id,
                EmailVerificationCodeRow.created_at >= since,
            )
        )
        with self.sessions() as session:
            return int(session.scalar(stmt) or 0)

    def increment_attempts(self, code_id) -> int:
        with self.sessions.begin() as session:
            session.execute(
                update(EmailVerificationCodeRow)
                .where(EmailVerificationCodeRow.id == code_id)
                .values(attempts=EmailVerificationCodeRow.attempts + 1)
            )
            row = session.get(EmailVerificationCodeRow, code_id)
            return row.attempts if row else 0

    def delete_for_user(self, user_id) -> None:
        with self.sessions.begin() as session:
            session.execute(
                delete(EmailVerificationCodeRow).where(
                    EmailVerificationCodeRow.user_id == user_id
                )
            )


class InMemoryVerificationCodeRepository(VerificationCodeRepository):
    def __init__(self):
        self.items: dict = {}
        self.lock = Lock()

    def add(self, code: EmailVerificationCode) -> EmailVerificationCode:
        with self.lock:
            self.items[code.id] = code
        return code

    def latest_for_user(self, user_id) -> EmailVerificationCode | None:
        with self.lock:
            matches = [c for c in self.items.values() if c.user_id == user_id]
        if not matches:
            return None
        matches.sort(key=lambda c: c.created_at, reverse=True)
        return matches[0]

    def count_since(self, user_id, since: datetime) -> int:
        with self.lock:
            return sum(
                1
                for c in self.items.values()
                if c.user_id == user_id and c.created_at >= since
            )

    def increment_attempts(self, code_id) -> int:
        with self.lock:
            code = self.items.get(code_id)
            if code is None:
                return 0
            updated = replace(code, attempts=code.attempts + 1)
            self.items[code_id] = updated
            return updated.attempts

    def delete_for_user(self, user_id) -> None:
        with self.lock:
            for key in [k for k, v in self.items.items() if v.user_id == user_id]:
                del self.items[key]
