import os
import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from helpers import auth
from test_unified_db import migrate


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="Requires isolated PostgreSQL database"
)
def test_postgres_persistence():
    migrate(os.environ["TEST_DATABASE_URL"])  # PostgreSQL schema comes only from Alembic
    config = Settings(
        database_url=os.environ["TEST_DATABASE_URL"], jwt_secret="test-secret-0123456789abcdef0123456789"
    )
    with TestClient(create_app(config)) as c:
        h = auth(c, email="pg-persistence@example.com")
        response = c.post(
            "/api/listings",
            json=dict(
                category="Смартфоны",
                brand="Apple",
                condition="new",
                title="Телефон",
                price=10000,
            ),
            headers=h,
        )
        assert response.status_code == 201
        row = response.json()
    with TestClient(create_app(config)) as c:
        assert row in c.get("/api/listings", params={"q": "телефон"}).json()
        assert c.delete("/api/listings/" + row["id"], headers=h).status_code == 204


@pytest.mark.skipif(
    not (Settings.ml_dir / "artifacts/model.joblib").exists(),
    reason="Run ml/train.py first",
)
def test_model():
    with TestClient(create_app(Settings(estimator="lgbm"))) as c:
        response = c.post(
            "/api/estimate",
            json=dict(category="Ноутбуки", brand="Lenovo", condition="used", title="ThinkPad T480"),
        )
        assert response.status_code == 200
        assert response.json()["market_price"] > 0
        prices = []
        for title in ("iPhone 15 Pro Max", "iPhone 17 Pro Max"):
            estimate = c.post(
                "/api/estimate",
                json=dict(
                    category="Смартфоны", brand="Apple", condition="used", title=title
                ),
            )
            assert estimate.status_code == 200
            prices.append(estimate.json()["market_price"])
        assert prices[0] < prices[1]
