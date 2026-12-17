from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    LargeBinary,
    MetaData,
    String,
)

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
    created_at: Mapped[datetime] = mapped_column(default=_now)
    display_name: Mapped[str] = mapped_column(String(50), server_default="Продавец")
    city: Mapped[str] = mapped_column(String(50), server_default="")
    about: Mapped[str] = mapped_column(String(300), server_default="")
    avatar_url: Mapped[str] = mapped_column(String(80), server_default="")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # "email" (the link), "migration" (marked by 0006) or NULL while not confirmed.
    email_verified_via: Mapped[str | None] = mapped_column(String(16))


class EmailVerificationRow(Base):
    """A confirmation link: only the SHA-256 of its token, so a database leak opens nothing."""

    __tablename__ = "email_verifications"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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
    # Photo search vector: 1280 float16 values (2.5 KB); empty until indexed.
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary)
