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
