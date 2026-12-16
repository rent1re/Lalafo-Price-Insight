from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.infrastructure.db.models import ListingRow
from app.infrastructure.db.session import open_database
from helpers import auth
from test_unified_db import ESTIMATE, app_for

# The seeded demo market prices this phone at 60 000: fair is 51 000..69 000.
PRICES = {"below_market": 40000, "fair": 60000, "overpriced": 90000}


@pytest.fixture
def client(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=0)) as c:
        yield c


def publish(c, headers, price, **extra):
    res = c.post("/api/listings", json=ESTIMATE | {"price": price} | extra, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def test_listing_page_has_feed_fields_estimate_and_similar(client):
    h = auth(client)
    mine = publish(client, h, 40000, description="Батарея 90%")
    res = client.get(f"/api/listings/{mine['id']}")
    assert res.status_code == 200
    body = res.json()
    feed_item = client.get("/api/listings").json()[0]
    assert {k: body[k] for k in feed_item} == feed_item  # the same fields and label as in the feed
    assert body["description"] == "Батарея 90%"
    assert body["range_min"] <= body["market_price"] <= body["range_max"]
    assert body["quick_sale_price"] == body["range_min"] and body["data_source"] == "demo"
    assert len(body["similar"]) == 5
    assert "email" not in body and "password_hash" not in body


@pytest.mark.parametrize("label, price", PRICES.items())
def test_listing_page_label_matches_the_price(client, label, price):
    item = publish(client, auth(client), price)
    assert client.get(f"/api/listings/{item['id']}").json()["label"] == label


def test_is_owner_only_for_the_author(client):
    owner = auth(client)
    item = publish(client, owner, 60000)
    url = f"/api/listings/{item['id']}"
    assert client.get(url, headers=owner).json()["is_owner"] is True
    other = auth(client, email="other@example.com")
    assert client.get(url, headers=other).json()["is_owner"] is False
    assert client.get(url).json()["is_owner"] is False
    stale = {"Authorization": "Bearer not-a-token"}
    res = client.get(url, headers=stale)  # a stale token still opens the public page
    assert res.status_code == 200 and res.json()["is_owner"] is False


def test_unknown_and_malformed_ids(client):
    assert client.get(f"/api/listings/{uuid4()}").status_code == 404
    assert client.get("/api/listings/not-a-uuid").status_code == 422


def test_deleted_listing_gives_404(client):
    h = auth(client)
    item = publish(client, h, 60000)
    assert client.delete(f"/api/listings/{item['id']}", headers=h).status_code == 204
    assert client.get(f"/api/listings/{item['id']}").status_code == 404


def test_seeded_market_rows_open_too(tmp_path):
    app = app_for(tmp_path, real_rows=0)
    _, sessions = open_database(f"sqlite:///{tmp_path / 'app.db'}")
    with sessions() as s:
        seeded = s.scalars(select(ListingRow).where(ListingRow.source == "synthetic").limit(3)).all()
    with TestClient(app) as c:
        for row in seeded:
            res = c.get(f"/api/listings/{row.id}")
            assert res.status_code == 200, res.text
            body = res.json()
            assert body["source"] == "synthetic" and body["owner_id"] is None
            assert body["is_owner"] is False
