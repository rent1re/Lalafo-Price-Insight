"""Alembic environment: models from app.infrastructure.db, URL from DATABASE_URL."""

import os
from logging.config import fileConfig
from alembic import context
from sqlalchemy import create_engine, pool
from app.infrastructure.db.models import Base
from app.infrastructure.db.session import normalize_database_url

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

# Tests pass the URL in the config; deploys pass DATABASE_URL.
url = config.get_main_option("sqlalchemy.url") or os.getenv("DATABASE_URL", "")
if not url:
    raise RuntimeError("DATABASE_URL is not set")
url = normalize_database_url(url)


def run_migrations_offline() -> None:
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
