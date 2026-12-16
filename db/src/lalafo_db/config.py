"""Database configuration loaded strictly from environment variables."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _require_database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set. Run scripts/init-secrets.ps1 or configure .env first."
        )
    return url


@dataclass(frozen=True)
class Settings:
    """Application database settings."""

    database_url: str = _require_database_url()
    ssl_mode: str = os.getenv("DB_SSL_MODE", "require")
    sql_echo: bool = os.getenv("SQL_ECHO", "false").lower() == "true"


settings = Settings()
