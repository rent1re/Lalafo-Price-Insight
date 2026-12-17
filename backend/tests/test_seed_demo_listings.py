"""The demo seed script, through the public API on a test database with real market data."""

import io
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.infrastructure.db.seed_market import seed as seed_market
from app.infrastructure.db.session import open_database
from app.main import create_app
from helpers import auth
from scripts.seed_demo_listings import (
    DEMO_CITY,
    DEMO_SELLER_NAME,
    ITEMS,
    MAX_PHOTO_BYTES,
    MAX_WIDTH,
    Api,
    SeedError,
    delete_demo,
    feed_order,
    seed,
)

ML = Path(__file__).resolve().parents[2] / "ml"
SECRET = "test-secret-0123456789abcdef0123456789"
ENV = {"DEMO_SELLER_EMAIL": "demo@example.com", "DEMO_SELLER_PASSWORD": "demo-pass-123"}
IPHONE = dict(category="Смартфоны", brand="Apple", condition="used", title="iPhone 14 128 ГБ")


@pytest.fixture
def client(tmp_path):
    url = f"sqlite:///{tmp_path / 'demo.db'}"
    engine, sessions = open_database(url)
    seed_market(sessions, ML / "data")
    engine.dispose()
    with TestClient(create_app(Settings(database_url=url, jwt_secret=SECRET))) as c:
        yield c


def quiet(*_):
    pass


def feed(client):
    return client.get("/api/listings", params={"limit": 100}).json()


def test_every_category_gets_five_listings_with_unique_titles(client):
    counts = Counter(item.category for item in ITEMS)
    assert set(counts) == set(client.get("/api/categories").json())
    assert set(counts.values()) == {5}
    assert len({item.title for item in ITEMS}) == len(ITEMS) <= 50  # photos per account
    assert sorted(feed_order(ITEMS), key=ITEMS.index) == list(ITEMS)


def test_dry_run_changes_nothing(client):
    lines = []
    result = seed(Api(client), ENV, dry_run=True, out=lines.append)
    assert len(result["created"]) == len(ITEMS)
    assert feed(client) == []
    assert client.post("/api/auth/login", json={
        "email": ENV["DEMO_SELLER_EMAIL"], "password": ENV["DEMO_SELLER_PASSWORD"]
    }).status_code == 401  # the account was not registered
    assert any("будет создано" in line for line in lines)


def test_seed_is_idempotent_and_marks_the_demo_seller(client):
    first = seed(Api(client), ENV, dry_run=False, out=quiet)
    second = seed(Api(client), ENV, dry_run=False, out=quiet)
    assert len(first["created"]) == len(ITEMS) and first["skipped"] == []
    assert second["created"] == [] and len(second["skipped"]) == len(ITEMS)

    listings = feed(client)
    assert len(listings) == len(ITEMS)
    assert {(x["seller"]["display_name"], x["seller"]["city"]) for x in listings} == {
        (DEMO_SELLER_NAME, DEMO_CITY)
    }
    assert {x["source"] for x in listings} == {"user"}
    # All three labels, and groups with too little data stay without a price label.
    assert {"below_market", "fair", "overpriced", None} <= {x["label"] for x in listings}

    photo = client.get(listings[0]["photo_url"])
    assert photo.headers["content-type"] == "image/jpeg"
    assert len(photo.content) <= MAX_PHOTO_BYTES
    assert Image.open(io.BytesIO(photo.content)).width <= MAX_WIDTH


def test_demo_listings_never_reach_the_market_estimate(client):
    before = client.post("/api/estimate", json=IPHONE).json()
    seed(Api(client), ENV, dry_run=False, out=quiet)
    after = client.post("/api/estimate", json=IPHONE).json()
    assert after == before


def test_delete_demo_removes_only_demo_listings_and_frees_photos(client):
    other = auth(client, "someone@example.com")
    client.post("/api/listings", json=IPHONE | {"price": 25000}, headers=other)
    seed(Api(client), ENV, dry_run=False, out=quiet)

    assert len(delete_demo(Api(client), ENV, dry_run=True, out=quiet)) == len(ITEMS)
    assert len(feed(client)) == len(ITEMS) + 1  # dry run deleted nothing

    assert len(delete_demo(Api(client), ENV, dry_run=False, out=quiet)) == len(ITEMS)
    assert [x["title"] for x in feed(client)] == [IPHONE["title"]]
    # Photos left with their listings, so a second seed fits the 50 photos per account.
    assert len(seed(Api(client), ENV, dry_run=False, out=quiet)["created"]) == len(ITEMS)


def test_refuses_an_account_that_is_not_the_demo_seller(client):
    client.post("/api/auth/register", json={
        "email": "me@example.com", "password": "my-own-pass-1", "display_name": "Илья"
    })
    mine = {"DEMO_SELLER_EMAIL": "me@example.com", "DEMO_SELLER_PASSWORD": "my-own-pass-1"}
    with pytest.raises(SeedError):
        seed(Api(client), mine, dry_run=False, out=quiet)
    with pytest.raises(SeedError):
        delete_demo(Api(client), mine, dry_run=False, out=quiet)
    with pytest.raises(SeedError):
        seed(Api(client), {}, dry_run=True, out=quiet)  # no credentials at all


def upload(client, headers):
    image = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(image, "JPEG")
    files = {"file": ("a.jpg", image.getvalue(), "image/jpeg")}
    return client.post("/api/photos", files=files, headers=headers).json()["photo_url"]


def test_deleting_a_listing_deletes_its_photo_but_not_an_avatar(client):
    headers = auth(client)
    url = upload(client, headers)
    listing = client.post("/api/listings", json=IPHONE | {"price": 25000, "photo_url": url},
                          headers=headers).json()
    assert client.delete(f"/api/listings/{listing['id']}", headers=headers).status_code == 204
    assert client.get(url).status_code == 404

    avatar = upload(client, headers)
    client.patch("/api/users/me", json={"avatar_url": avatar}, headers=headers)
    listing = client.post("/api/listings", json=IPHONE | {"price": 25000, "photo_url": avatar},
                          headers=headers).json()
    client.delete(f"/api/listings/{listing['id']}", headers=headers)
    assert client.get(avatar).status_code == 200


def test_a_photo_shared_by_two_listings_stays_until_the_last_one(client):
    headers = auth(client)
    url = upload(client, headers)
    ids = [client.post("/api/listings", json=IPHONE | {"price": p, "photo_url": url},
                       headers=headers).json()["id"] for p in (25000, 26000)]
    client.delete(f"/api/listings/{ids[0]}", headers=headers)
    assert client.get(url).status_code == 200
    client.delete(f"/api/listings/{ids[1]}", headers=headers)
    assert client.get(url).status_code == 404
