"""Seed the market dataset into PostgreSQL: python -m app.seed_market

Runs in backend/start.sh after `alembic upgrade head` and before uvicorn.
"""

import sys
from app.config import Settings
from app.infrastructure.db.seed_market import seed
from app.infrastructure.db.session import open_database


def main() -> int:
    settings = Settings.from_env()
    if not settings.database_url:
        print("DATABASE_URL is not set: nothing to seed")
        return 0
    engine, sessions = open_database(settings.database_url)
    try:
        print("Seeded market data:", seed(sessions, settings.ml_dir / "data"))
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
