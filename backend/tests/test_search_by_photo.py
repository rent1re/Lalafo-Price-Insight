"""POST /api/search/by-photo: closest listings first, size and type checks, throttling, the flag."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from helpers import auth
from test_photo_vectors import ColourEmbedder, jpeg

LISTING = dict(category="Смартфоны", brand="Apple", condition="used", title="iPhone 13", price=30000)
RED, GREEN, BLUE = (230, 20, 20), (20, 200, 30), (20, 40, 220)


def search(c, content, kind="image/jpeg"):
    return c.post("/api/search/by-photo", files={"file": ("q.jpg", content, kind)})


def publish(c, h, colour, title):
    url = c.post("/api/photos", files={"file": ("p.jpg", jpeg(colour), "image/jpeg")}, headers=h).json()["photo_url"]
    r = c.post("/api/listings", json=LISTING | {"title": title, "photo_url": url}, headers=h)
    assert r.status_code == 201, r.text


@pytest.fixture(params=["memory", "sqlite"])
def c(request, tmp_path):
    url = f"sqlite:///{tmp_path / 's.db'}" if request.param == "sqlite" else ""
    app = create_app(Settings(estimator="stub", database_url=url), embedder=ColourEmbedder())
    with TestClient(app) as client:
        h = auth(client)
        for colour, title in [(RED, "Красный"), (GREEN, "Зелёный"), (BLUE, "Синий")]:
            publish(client, h, colour, title)
        client.post("/api/listings", json=LISTING | {"title": "Без фото"}, headers=h)
        yield client


def test_closest_listing_comes_first_and_carries_the_card_fields(c):
    r = search(c, jpeg((210, 40, 30), (1200, 900)))
    assert r.status_code == 200, r.text
    found = r.json()
    assert [x["title"] for x in found][0] == "Красный"
    assert "Без фото" not in [x["title"] for x in found]
    first = found[0]
    assert 0 <= found[-1]["similarity"] <= first["similarity"] <= 1
    assert first["photo_url"] and first["seller"]["display_name"] and "label" in first
    assert "email" not in first["seller"]


def test_query_photo_is_not_stored(c):
    before = len(c.app.state.photo_vectors.all())
    search(c, jpeg(GREEN))
    assert len(c.app.state.photo_vectors.all()) == before


@pytest.mark.parametrize(
    ("content", "status"),
    [(b"", 422), (b"GIF89a....", 422), (b"\xff\xd8\xff" + b"0" * 100, 422)],
)
def test_bad_files(c, content, status):
    assert search(c, content).status_code == status


def test_too_big_file(c):
    r = search(c, b"\xff\xd8\xff" + b"0" * 5_000_000)
    assert r.status_code == 422 and "5 МБ" in r.json()["detail"]


def test_ten_searches_a_minute(c):
    for _ in range(10):
        assert search(c, jpeg(BLUE)).status_code == 200
    r = search(c, jpeg(BLUE))
    assert r.status_code == 429 and r.headers["retry-after"] == "60"
    assert r.json()["code"] == "too_many_searches"


def test_off_by_default():
    with TestClient(create_app(Settings(estimator="stub"))) as client:
        assert search(client, jpeg(RED)).status_code == 404
