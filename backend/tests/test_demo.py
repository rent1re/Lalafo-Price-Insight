import csv
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app, build_markets
from helpers import auth


@pytest.mark.parametrize(
    "title,condition,expected",
    [
        ("iPhone 17 Pro Max", "used", 90000),
        ("Продам айфон 15 про макс 256 гб", "used", 60000),
        ("15 Pro Max 512GB", "used", 68000),
        ("Apple iPhone 15 Pro Max 1 ТБ", "used", 75000),
        ("iPhone 15 Pro 256", "used", 53000),
        ("iPhone 15 256GB", "used", 43000),
        ("iPhone 17 Pro Max", "new", 112500),
    ],
)
def test_demo_price(title, condition, expected):
    with TestClient(create_app(Settings())) as client:
        payload = dict(
            category="Смартфоны", brand="Apple", title=title, condition=condition
        )
        estimate = client.post("/api/estimate", json=payload).json()
        assert estimate["market_price"] == expected
        assert estimate["sample_size"] == 5
        row = client.post(
            "/api/listings", json=payload | {"price": expected}, headers=auth(client)
        ).json()
        assert row["label"] == "fair"
        assert client.get("/api/listings").json()[0]["market_price"] == expected


def test_catalog_roundtrip():
    estimator = build_markets(Settings())[0].estimator
    counts = Counter()
    with (Settings.ml_dir / "data/demo.csv").open(encoding="utf-8") as source:
        for row in csv.DictReader(source):
            key = estimator.resolve(
                row["category"],
                row["brand"],
                row["condition"],
                row["title"],
                row["description"],
            )
            assert key[3:] == (row["model"], row["storage_gb"])
            counts[key] += 1
    assert len(counts) == 66 * 4
    assert set(counts.values()) == {5}
