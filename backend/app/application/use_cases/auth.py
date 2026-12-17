from dataclasses import dataclass
from typing import Callable
from app.application.ports import (
    EmailTaken,
    LoginAttempts,
    PasswordHasher,
    TokenService,
    UserRepository,
)
from app.domain.entities import (
    DEFAULT_DISPLAY_NAME,
    MIN_PASSWORD_LENGTH,
    User,
    clean_profile,
    normalize_email,
)


class InvalidRegistration(Exception):
    pass


class InvalidCredentials(Exception):
    """Wrong email or password. The message never says which one."""


class TooManyAttempts(Exception):
    pass


class Unauthorized(Exception):
    pass


@dataclass(frozen=True)
class Session:
    token: str
    user: User


class RegisterUser:
    def __init__(
        self,
        users: UserRepository,
        hasher: PasswordHasher,
        on_registered: Callable[[User], None] | None = None,
    ):
        # on_registered: the confirmation email (SendVerification.after_registration).
        self.users, self.hasher, self.on_registered = users, hasher, on_registered

    def execute(
        self, email: str, password: str, display_name: str | None = None
    ) -> User:
        try:
            email = normalize_email(email)
        except ValueError:
            raise InvalidRegistration("Некорректный email") from None
        try:
            name, _, _ = clean_profile(display_name or DEFAULT_DISPLAY_NAME, "", "")
        except ValueError as exc:
            raise InvalidRegistration(str(exc)) from None
        if len(password) < MIN_PASSWORD_LENGTH:
            raise InvalidRegistration(
                f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов"
            )
        if self.users.by_email(email) is not None:
            raise EmailTaken(email)
        user = self.users.add(
            User(email, self.hasher.hash(password), display_name=name)
        )
        if self.on_registered is not None:
            self.on_registered(user)
        return user


class LoginUser:
    def __init__(
        self,
        users: UserRepository,
        hasher: PasswordHasher,
        tokens: TokenService,
        attempts: LoginAttempts,
    ):
        self.users, self.hasher, self.tokens, self.attempts = (
            users,
            hasher,
            tokens,
            attempts,
        )
        # Verified when the email is unknown, so both cases take the same time.
        self._dummy_hash = hasher.hash("dummy-password-for-timing")

    def execute(self, email: str, password: str) -> Session:
        key = email.strip().lower()
        if self.attempts.blocked(key):
            raise TooManyAttempts(key)
        user = self.users.by_email(key)
        ok = self.hasher.verify(
            password, user.password_hash if user else self._dummy_hash
        )
        if user is None or not ok:
            self.attempts.failed(key)
            raise InvalidCredentials()
        self.attempts.reset(key)
        return Session(self.tokens.issue(user.id), user)


class GetCurrentUser:
    def __init__(self, users: UserRepository, tokens: TokenService):
        self.users, self.tokens = users, tokens

    def execute(self, token: str | None) -> User:
        user_id = self.tokens.verify(token) if token else None
        user = self.users.get(user_id) if user_id else None
        if user is None:
            raise Unauthorized()
        return user
