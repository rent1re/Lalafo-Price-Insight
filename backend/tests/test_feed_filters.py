"""Feed sorting and the price and condition filters, on both repositories."""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.config import Settings
from helpers import auth

LISTINGS = [
    ("iPhone 13 128", "used", 24000),
    ("iPhone 13 256", "new", 41000),
    ("iPhone 13 64", "used", 18000),
    ("iPhone 13 128 копия", "broken", 9000),
]


@pytest.fixture
def client():
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        h = auth(c)
        for title, condition, price in LISTINGS:
            body = dict(category="Смартфоны", brand="Apple", condition=condition, title=title, price=price)
            assert c.post("/api/listings", json=body, headers=h).status_code == 201
        yield c


def prices(client, **params):
    return [r["price"] for r in client.get("/api/listings", params=params).json()]


def test_sort(client):
    assert prices(client) == [9000, 18000, 41000, 24000]  # newest first
    assert prices(client, sort="cheap") == [9000, 18000, 24000, 41000]
    assert prices(client, sort="expensive") == [41000, 24000, 18000, 9000]
    assert prices(client, sort="cheap", limit=2, offset=2) == [24000, 41000]


def test_price_and_condition(client):
    assert prices(client, price_min=18000, price_max=24000, sort="cheap") == [18000, 24000]
    assert prices(client, condition="used", sort="cheap") == [18000, 24000]
    assert prices(client, condition="used", price_min=20000) == [24000]
    assert client.get("/api/listings", params=dict(price_min=5, price_max=1)).status_code == 422
    assert client.get("/api/listings", params=dict(sort="random")).status_code == 422
    assert client.get("/api/listings", params=dict(condition="mint")).status_code == 422
