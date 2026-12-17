from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.infrastructure.db.session import normalize_database_url

ORIGIN = "https://lalafo-price-insight.vercel.app"


@pytest.mark.parametrize(
    "url,expected",
    [
        ("postgres://u:p@host:5432/db", "postgresql+psycopg://u:p@host:5432/db"),
        ("postgresql://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        (
            "postgresql://u:p@ep-x.neon.tech/db?sslmode=require",
            "postgresql+psycopg://u:p@ep-x.neon.tech/db?sslmode=require",
        ),
        ("postgresql+psycopg://u:p@db/lalafo", "postgresql+psycopg://u:p@db/lalafo"),
        ("sqlite:///x.db", "sqlite:///x.db"),
    ],
)
def test_normalize_database_url(url, expected):
    assert normalize_database_url(url) == expected


def test_health():
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        assert c.get("/api/health").json() == {
            "status": "ok",
            "data_source": "demo",
            "features": {"email_verification": False, "email_verification_required": False, "photo_search": False},
        }


def test_cors_allows_only_frontend_url(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", f"{ORIGIN}/, http://localhost:5173")
    settings = Settings.from_env()
    assert settings.cors_origins == [ORIGIN, "http://localhost:5173"]
    with TestClient(create_app(settings)) as c:
        ok = c.get("/api/health", headers={"Origin": ORIGIN})
        assert ok.headers["access-control-allow-origin"] == ORIGIN
        preflight = c.options(
            "/api/listings",
            headers={"Origin": ORIGIN, "Access-Control-Request-Method": "DELETE"},
        )
        assert preflight.status_code == 200
        other = c.get("/api/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in other.headers


def test_cors_off_without_frontend_url():
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        response = c.get("/api/health", headers={"Origin": ORIGIN})
        assert "access-control-allow-origin" not in response.headers


def test_dockerfile_ends_with_prod_stage_running_start_script():
    root = Path(__file__).resolve().parents[2]
    lines = (root / "backend/Dockerfile").read_text(encoding="utf8").splitlines()
    stages = [line for line in lines if line.startswith("FROM ")]
    assert stages[-1] == "FROM api AS prod"
    assert lines[-1] == 'CMD ["sh","/srv/backend/start.sh"]'
    script = (root / "backend/start.sh").read_bytes()
    assert b"\r\n" not in script and b'--port "${PORT:-8000}"' in script
    text = script.decode()
    steps = [text.index(s) for s in ("alembic upgrade head", "python -m app.seed_market", "exec uvicorn")]
    assert steps == sorted(steps), "migrate, then seed, then serve"
