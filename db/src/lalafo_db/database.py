"""SQLAlchemy engine, declarative base, and session helpers."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from lalafo_db.config import settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base ORM class with consistent PostgreSQL constraint naming."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _build_connect_args() -> dict[str, Any]:
    if not settings.database_url.startswith("postgresql"):
        return {}
    connect_args: dict[str, Any] = {"connect_timeout": 10}
    if "sslmode=" not in settings.database_url:
        connect_args["sslmode"] = settings.ssl_mode
    return connect_args


engine = create_engine(
    settings.database_url,
    echo=settings.sql_echo,
    pool_pre_ping=True,
    connect_args=_build_connect_args(),
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def get_session() -> Iterator[Session]:
    """Provide a transactional database session scope."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
