from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .models import Base


def normalize_database_url(url: str) -> str:
    """Hosts give postgres:// or postgresql://; SQLAlchemy needs the psycopg 3 driver.

    Query parameters such as sslmode are kept as they are.
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def open_database(url):
    """PostgreSQL schema comes only from Alembic (alembic upgrade head).

    SQLite is used by tests only and gets its schema from the models.
    """
    engine = create_engine(normalize_database_url(url), pool_pre_ping=True)
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
    return engine, sessionmaker(engine)
