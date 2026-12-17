import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable
from uuid import UUID
from app.application.ports import (
    EmailDeliveryFailed,
    EmailSender,
    TokenService,
    UserRepository,
    VerificationRecord,
    VerificationStore,
)
from app.domain.entities import User, mask_email
from .auth import Session

log = logging.getLogger("uvicorn.error")

TOKEN_LIFETIME = timedelta(hours=24)
# Resending: once a minute and five times an hour per account.
LIMITS = ((timedelta(minutes=1), 1), (timedelta(hours=1), 5))


class AlreadyVerified(Exception):
    pass


class TooManyEmails(Exception):
    def __init__(self, retry_after: int):
        super().__init__(retry_after)
        self.retry_after = retry_after


class VerificationFailed(Exception):
    """code: token_invalid, token_expired or token_used; the UI words each one."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class EmailNotVerified(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(at: datetime) -> datetime:
    # SQLite gives naive datetimes back; they were stored in UTC.
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class SendVerification:
    """Emails a one-time link (24 hours). Only the token's hash is stored."""

    def __init__(
        self,
        store: VerificationStore,
        sender: EmailSender,
        app_url: str,
        clock: Callable[[], datetime] = _now,
    ):
        self.store, self.sender, self.clock = store, sender, clock
        self.app_url = app_url.rstrip("/")

    def execute(self, user: User) -> None:
        if user.email_verified:
            raise AlreadyVerified()
        now = self.clock()
        for window, most in LIMITS:
            if self.store.sent_since(user.id, now - window) >= most:
                raise TooManyEmails(int(window.total_seconds()))
        token = secrets.token_urlsafe(32)
        link = f"{self.app_url}/verify-email?token={token}"
        # Stored after the provider took the message: a failed send costs no attempt.
        self.sender.send(user.email, *message(user.display_name, link))
        self.store.add(
            VerificationRecord(hash_token(token), user.id, now, now + TOKEN_LIFETIME)
        )

    def after_registration(self, user: User) -> None:
        """Registration succeeds even when the email does not go out: «send again» exists."""
        try:
            self.execute(user)
        except EmailDeliveryFailed as exc:
            log.warning("Verification email to %s failed: %s", mask_email(user.email), exc)


class VerifyEmail:
    """The link from the email: marks the address confirmed and signs the user in."""

    def __init__(
        self,
        store: VerificationStore,
        users: UserRepository,
        tokens: TokenService,
        clock: Callable[[], datetime] = _now,
    ):
        self.store, self.users, self.tokens, self.clock = store, users, tokens, clock

    def execute(self, token: str) -> Session:
        record = self.store.get(hash_token(token)) if token else None
        if record is None:
            raise VerificationFailed("token_invalid")
        now = self.clock()
        if record.used_at is not None:
            raise VerificationFailed("token_used")
        if _aware(record.expires_at) <= now:
            raise VerificationFailed("token_expired")
        if not self.store.use(record.token_hash, now):
            raise VerificationFailed("token_used")
        user = self.users.mark_verified(record.user_id, now)
        if user is None:  # the account was deleted meanwhile
            raise VerificationFailed("token_invalid")
        return Session(self.tokens.issue(user.id), user)


def require_verified(users: UserRepository, user_id: UUID, required: bool) -> None:
    """With EMAIL_VERIFICATION_REQUIRED, publishing waits for a confirmed address."""
    if not required:
        return
    user = users.get(user_id)
    if user is None or not user.email_verified:
        raise EmailNotVerified()


def message(name: str, link: str) -> tuple[str, str, str]:
    subject = "Подтвердите почту — Lalafo Price Insight"
    text = (
        f"Здравствуйте, {name}!\n\n"
        "Чтобы подтвердить почту и войти, откройте ссылку:\n"
        f"{link}\n\n"
        "Ссылка действует 24 часа и сработает один раз. "
        "Если вы не регистрировались, просто удалите это письмо."
    )
    html = (
        f"<p>Здравствуйте, {_escape(name)}!</p>"
        "<p>Чтобы подтвердить почту и войти, нажмите кнопку:</p>"
        f'<p><a href="{_escape(link)}" style="display:inline-block;padding:12px 20px;'
        'background:#08764e;color:#fff;border-radius:8px;text-decoration:none">'
        "Подтвердить почту</a></p>"
        f'<p>Или откройте ссылку: <a href="{_escape(link)}">{_escape(link)}</a></p>'
        "<p>Ссылка действует 24 часа и сработает один раз. "
        "Если вы не регистрировались, просто удалите это письмо.</p>"
    )
    return subject, text, html


def _escape(value: str) -> str:
    return (
        value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
