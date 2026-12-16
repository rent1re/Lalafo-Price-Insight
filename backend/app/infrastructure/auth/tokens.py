from datetime import datetime, timedelta, timezone
from uuid import UUID
import jwt
from app.application.ports import TokenService

ALGORITHM = "HS256"
MIN_SECRET_BYTES = 32  # RFC 7518: an HS256 key should be at least as long as the hash.


class JwtTokenService(TokenService):
    def __init__(self, secret: str, lifetime: timedelta = timedelta(hours=24)):
        if len(secret.encode()) < MIN_SECRET_BYTES:
            raise ValueError(f"JWT secret must be at least {MIN_SECRET_BYTES} bytes")
        self.secret, self.lifetime = secret, lifetime

    def issue(self, user_id: UUID) -> str:
        now = datetime.now(timezone.utc)
        claims = {"sub": str(user_id), "iat": now, "exp": now + self.lifetime}
        return jwt.encode(claims, self.secret, algorithm=ALGORITHM)

    def verify(self, token: str) -> UUID | None:
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=[ALGORITHM],
                options={"require": ["sub", "exp"]},
            )
            return UUID(claims["sub"])
        except (jwt.PyJWTError, ValueError, TypeError):
            return None
