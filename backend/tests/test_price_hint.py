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
        fair_min=8500,
        fair_max=11500,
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


def rows_of(n, category="Смартфоны", brand="Apple", model="iPhone 13", storage="128", base=24000):
    return [
        dict(category=category, brand=brand, condition="used", model=model, storage_gb=storage,
             price=base + 100 * i)
        for i in range(n)
    ]


def test_unrecognized_model_gets_no_invented_price():
    """No average over other models or brands is passed off as this item's price
    (bug seen on prod: «Nokia 3310» got the smartphone median)."""
    from app.application.ports import EstimateUnavailable
    from app.infrastructure.ml.baseline_estimator import BaselineEstimator

    est = BaselineEstimator(rows_of(60) + rows_of(60, brand="Samsung", model="Galaxy S24"))
    exact = est.estimate("Смартфоны", "Apple", "used", "iPhone 13 128 ГБ")
    assert exact.match == "model" and exact.confidence == "high"
    for brand, title in (("Apple", "что-то непонятное"), ("Nokia", "3310")):
        with pytest.raises(EstimateUnavailable):
            est.estimate("Смартфоны", brand, "used", title)


@pytest.mark.parametrize("n, expected", [(2, None), (3, "low"), (4, "low"), (5, "medium"), (50, "high")])
def test_group_size_thresholds(n, expected):
    """Fewer than 3 listings: «нет данных»; 3–4: «мало данных» (low); 5 and more: ordinary."""
    from app.application.ports import EstimateUnavailable
    from app.infrastructure.ml.baseline_estimator import BaselineEstimator

    est = BaselineEstimator(rows_of(n) + rows_of(9, model="iPhone 14"))
    if expected is None:
        with pytest.raises(EstimateUnavailable):
            est.estimate("Смартфоны", "Apple", "used", "iPhone 13 128")
    else:
        found = est.estimate("Смартфоны", "Apple", "used", "iPhone 13 128")
        assert found.confidence == expected and found.sample_size == n


def test_categories_without_models_group_by_brand_and_condition():
    from app.application.ports import EstimateUnavailable
    from app.infrastructure.ml.baseline_estimator import BaselineEstimator

    tyres = rows_of(4, category="Шины", brand="Michelin", model="", storage="", base=8000)
    est = BaselineEstimator(rows_of(5) + tyres)
    found = est.estimate("Шины", "michelin", "used", "Michelin зимние R16")
    assert found.match == "brand" and found.confidence == "low" and found.sample_size == 4
    with pytest.raises(EstimateUnavailable):
        est.estimate("Шины", "Nokian", "used", "Nokian R16")


def test_model_words_are_replaced_only_as_whole_words():
    from app.infrastructure.ml.baseline_estimator import BaselineEstimator
    from pathlib import Path

    from app.infrastructure.ml.models import normalize

    assert normalize("Продаю айфон 14 про макс") == "продаю iphone 14 pro max"
    demo = BaselineEstimator(Path(__file__).resolve().parents[2] / "ml/data/demo.csv")
    key = demo.resolve("Смартфоны", "Poco", "used", "x6 pro 256", "")
    assert key[2:4] == ("xiaomi", "POCO X6 Pro")


def test_fair_bounds_match_the_label_thresholds():
    from app.domain.services import PriceLabeler

    labeler = PriceLabeler()
    low, high = labeler.fair_bounds(10001)
    assert labeler.label(low, 10001).value == "fair" and labeler.label(low - 1, 10001).value == "below_market"
    assert labeler.label(high, 10001).value == "fair" and labeler.label(high + 1, 10001).value == "overpriced"
