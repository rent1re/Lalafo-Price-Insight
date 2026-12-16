from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Integer, LargeBinary, MetaData, String

# Stable constraint names, so Alembic migrations can refer to them (taken from feature/database).
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def _now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UserRow(Base):
    __tablename__ = "users"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    avatar_url: Mapped[str] = mapped_column(String(512), default="")
    email_verified_at: Mapped[datetime | None] = mapped_column(nullable=True)
    notify_below_market: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_overpriced: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_email_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    saved_category: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)


class EmailVerificationCodeRow(Base):
    __tablename__ = "email_verification_codes"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime]
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(default=_now, index=True)


class PushSubscriptionRow(Base):
    __tablename__ = "push_subscriptions"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(String(1024), unique=True)
    p256dh: Mapped[str] = mapped_column(String(256))
    auth: Mapped[str] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(default=_now)


class ListingRow(Base):
    """One table for user listings and the market dataset (source lalafo or synthetic)."""

    __tablename__ = "listings"
    __table_args__ = (
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint(
            "condition IN ('new', 'like_new', 'used', 'broken')", name="condition_known"
        ),
        CheckConstraint("source IN ('user', 'lalafo', 'synthetic')", name="source_known"),
        CheckConstraint(
            "(source = 'user') = (owner_id IS NOT NULL)", name="owner_only_for_user"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(80), index=True)
    brand: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(120), default="")
    storage_gb: Mapped[str] = mapped_column(String(8), default="")
    condition: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(512))
    description: Mapped[str] = mapped_column(String(4000), default="")
    price: Mapped[int] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(16), default="user", index=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), unique=True)
    photo_url: Mapped[str] = mapped_column(String(512), default="")
    owner_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=_now, index=True)


class PhotoRow(Base):
    """A listing photo, already checked and stripped of metadata (see UploadPhoto)."""

    __tablename__ = "photos"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    media_type: Mapped[str] = mapped_column(String(16))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(default=_now)
