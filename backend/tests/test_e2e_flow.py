"""End-to-end tests for estimate -> create -> list(label) -> delete with listings.csv."""

import csv
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.infrastructure.db.seed_market import seed
from app.infrastructure.db.session import open_database
from app.main import create_app
from helpers import auth

ML = Path(__file__).resolve().parents[2] / "ml"
COLUMNS = [
    "source_url",
    "collected_at",
    "category",
    "brand",
    "model",
    "storage_gb",
    "condition",
    "title",
    "description",
    "price",
]


def _prepare_listings_dataset(tmp_path: Path, count: int = 55) -> Path:
    ml_dir = tmp_path / "ml"
    data_dir = ml_dir / "data"
    data_dir.mkdir(parents=True)
    with (data_dir / "listings.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for i in range(count):
            price = 58000 + (i % 5) * 1000  # 58k..62k, median 60k
            writer.writerow(
                {
                    "source_url": f"https://lalafo.kg/bishkek/ads/e2e-{i}",
                    "collected_at": "2026-12-17",
                    "category": "Смартфоны",
                    "brand": "Apple",
                    "model": "iPhone 15 Pro Max",
                    "storage_gb": "256",
                    "condition": "used",
                    "title": "iPhone 15 Pro Max 256 ГБ",
                    "description": "",
                    "price": str(price),
                }
            )
    return ml_dir


def _run_e2e_chain(client: TestClient) -> None:
    est_resp = client.post(
        "/api/estimate",
        json={
            "category": "Смартфоны",
            "brand": "Apple",
            "condition": "used",
            "title": "iPhone 15 Pro Max 256 ГБ",
            "price": 45000,
        },
    )
    assert est_resp.status_code == 200
    est = est_resp.json()
    assert est["market_price"] > 0
    assert est["quick_sale_price"] == est["range_min"]
    assert est["label"] == "below_market"
    assert len(est["similar"]) > 0

    headers = auth(client)

    low_resp = client.post(
        "/api/listings",
        json={
            "category": "Смартфоны",
            "brand": "Apple",
            "condition": "used",
            "title": "iPhone 15 Pro Max 256 ГБ дешёвый",
            "description": "Срочно",
            "price": 40000,
        },
        headers=headers,
    )
    assert low_resp.status_code == 201
    low = low_resp.json()
    assert low["label"] == "below_market"

    high_resp = client.post(
        "/api/listings",
        json={
            "category": "Смартфоны",
            "brand": "Apple",
            "condition": "used",
            "title": "iPhone 15 Pro Max 256 ГБ дорогой",
            "description": "Торг",
            "price": 90000,
        },
        headers=headers,
    )
    assert high_resp.status_code == 201
    high = high_resp.json()
    assert high["label"] == "overpriced"

    all_items = client.get("/api/listings").json()
    assert [item["id"] for item in all_items[:2]] == [high["id"], low["id"]]

    below_only = client.get("/api/listings", params={"label": "below_market"}).json()
    assert [item["id"] for item in below_only] == [low["id"]]

    over_only = client.get(
        "/api/listings",
        params={"category": "Смартфоны", "q": "дорогой", "label": "overpriced"},
    ).json()
    assert [item["id"] for item in over_only] == [high["id"]]

    for item in (low, high):
        del_resp = client.delete(f"/api/listings/{item['id']}", headers=headers)
        assert del_resp.status_code == 204
        assert client.delete(f"/api/listings/{item['id']}", headers=headers).status_code == 404

    remaining_ids = {item["id"] for item in client.get("/api/listings").json()}
    assert low["id"] not in remaining_ids and high["id"] not in remaining_ids


def test_e2e_chain_with_listings_csv_baseline(tmp_path):
    ml_dir = _prepare_listings_dataset(tmp_path)
    db_url = f"sqlite:///{tmp_path / 'e2e.db'}"
    engine, sessions = open_database(db_url)
    try:
        seed(sessions, ml_dir / "data")
    finally:
        engine.dispose()

    settings = Settings(
        database_url=db_url,
        estimator="baseline",
        ml_dir=ml_dir,
        dataset="listings.csv",
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health").json() == {
            "status": "ok",
            "data_source": "real",
            "features": {"email_verification": False, "email_verification_required": False, "photo_search": False},
        }
        _run_e2e_chain(client)


def test_e2e_chain_with_listings_csv_lgbm(tmp_path):
    pytest.importorskip("lightgbm")
    sys.path.insert(0, str(ML))
    import train  # noqa: E402

    ml_dir = _prepare_listings_dataset(tmp_path)
    artifact = train.train(ml_dir, "listings.csv")
    assert artifact.is_file()

    db_url = f"sqlite:///{tmp_path / 'e2e_lgbm.db'}"
    settings = Settings(
        database_url=db_url,
        estimator="lgbm",
        ml_dir=ml_dir,
        dataset="listings.csv",
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        _run_e2e_chain(client)
