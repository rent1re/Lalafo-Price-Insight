from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from uuid import UUID
from app.application.ports import (
    EmailSender,
    InvalidVerificationCode,
    TooManyCodeRequests,
    UserRepository,
    VerificationBlocked,
    VerificationCodeRepository,
)
from app.domain.entities import EmailVerificationCode, User

CODE_TTL = timedelta(minutes=15)
RESEND_COOLDOWN = timedelta(seconds=60)
HOURLY_LIMIT = 5
MAX_ATTEMPTS = 5


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_code(secret: str, user_id: UUID, code: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        f"{user_id}:{code}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


class SendVerificationCode:
    def __init__(
        self,
        codes: VerificationCodeRepository,
        sender: EmailSender,
        secret: str,
        clock=_utcnow,
    ):
        self.codes = codes
        self.sender = sender
        self.secret = secret
        self.clock = clock

    def send(self, user: User, enforce_rate_limit: bool = True) -> None:
        now = self.clock()
        if enforce_rate_limit:
            latest = self.codes.latest_for_user(user.id)
            if latest is not None and (now - latest.created_at) < RESEND_COOLDOWN:
                raise TooManyCodeRequests("Повторная отправка доступна через 60 секунд")
            if self.codes.count_since(user.id, now - timedelta(hours=1)) >= HOURLY_LIMIT:
                raise TooManyCodeRequests("Превышен лимит: не более 5 кодов в час")

        code = f"{secrets.randbelow(1_000_000):06d}"
        record = EmailVerificationCode(
            user_id=user.id,
            code_hash=hash_code(self.secret, user.id, code),
            expires_at=now + CODE_TTL,
            created_at=now,
        )
        self.codes.add(record)
        self.sender.send_verification_code(user.email, code)


class VerifyEmail:
    def __init__(
        self,
        users: UserRepository,
        codes: VerificationCodeRepository,
        secret: str,
        clock=_utcnow,
    ):
        self.users = users
        self.codes = codes
        self.secret = secret
        self.clock = clock

    def execute(self, user: User, raw_code: str) -> User:
        now = self.clock()
        latest = self.codes.latest_for_user(user.id)
        if latest is None or latest.expires_at < now:
            raise InvalidVerificationCode("Код не найден или истёк")
        if latest.attempts >= MAX_ATTEMPTS:
            raise VerificationBlocked("Превышено число попыток, запросите новый код")
        candidate_hash = hash_code(self.secret, user.id, raw_code.strip())
        if not hmac.compare_digest(candidate_hash, latest.code_hash):
            self.codes.increment_attempts(latest.id)
            raise InvalidVerificationCode("Неверный код подтверждения")

        updated = self.users.mark_verified(user.id, now)
        self.codes.delete_for_user(user.id)
        return updated or user
