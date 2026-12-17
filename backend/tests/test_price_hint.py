import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from helpers import auth

DRAFT = dict(category="Смартфоны", brand="Apple", condition="used", title="iPhone")


@pytest.fixture
def client():
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        yield c


def test_estimate_without_price_has_no_label(client):
    body = client.post("/api/estimate", json=DRAFT).json()
    assert body == dict(
        market_price=10000,
        range_min=8000,
        range_max=12000,
        sample_size=0,
        confidence="low",
        match="model",
        quick_sale_price=8000,
        data_source="demo",
        similar=[],
    )


@pytest.mark.parametrize(
    "price,label",
    [(8499, "below_market"), (8500, "fair"), (11500, "fair"), (11501, "overpriced")],
)
def test_estimate_with_price_returns_domain_label(client, price, label):
    body = client.post("/api/estimate", json=DRAFT | {"price": price}).json()
    assert body["market_price"] == 10000
    assert body["label"] == label
    listing = client.post(
        "/api/listings", json=DRAFT | {"price": price}, headers=auth(client)
    ).json()
    assert listing["label"] == label


@pytest.mark.parametrize("price", [0, -5, "9000", 10**12 + 1, 1.5])
def test_estimate_rejects_bad_price(client, price):
    assert client.post("/api/estimate", json=DRAFT | {"price": price}).status_code == 422


def test_fallback_to_brand_or_category_is_low_confidence_and_says_so():
    """An unrecognized model falls back to all listings of the brand or category: many rows,
    but different models, so the estimate must not claim high confidence (bug seen on prod:
    «Nokia 3310» got the smartphone median with confidence high)."""
    from app.infrastructure.ml.baseline_estimator import BaselineEstimator

    rows = [
        dict(category="Смартфоны", brand=b, condition="used", model=m, storage_gb="128", price=p)
        for b, m, base in (("Apple", "iPhone 13", 24000), ("Samsung", "Galaxy S24", 34000))
        for p in range(base, base + 60 * 100, 100)
    ]
    est = BaselineEstimator(rows)
    exact = est.estimate("Смартфоны", "Apple", "used", "iPhone 13 128 ГБ")
    assert exact.match == "model" and exact.confidence == "high"
    brand = est.estimate("Смартфоны", "Apple", "used", "что-то непонятное")
    assert brand.match == "brand" and brand.confidence == "low" and brand.sample_size == 60
    category = est.estimate("Смартфоны", "Nokia", "used", "3310")
    assert category.match == "category" and category.confidence == "low"
    assert category.sample_size == 120


def test_model_words_are_replaced_only_as_whole_words():
    from app.infrastructure.ml.baseline_estimator import BaselineEstimator
    from pathlib import Path

    from app.infrastructure.ml.models import normalize

    assert normalize("Продаю айфон 14 про макс") == "продаю iphone 14 pro max"
    demo = BaselineEstimator(Path(__file__).resolve().parents[2] / "ml/data/demo.csv")
    key = demo.resolve("Смартфоны", "Poco", "used", "x6 pro 256", "")
    assert key[2:4] == ("xiaomi", "POCO X6 Pro")
