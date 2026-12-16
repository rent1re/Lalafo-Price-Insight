"""Seller profile: public page without email, editing only your own profile, seller on listings."""

from uuid import uuid4
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from app.infrastructure.db.models import ListingRow
from app.infrastructure.db.session import open_database
from helpers import PASSWORD, auth
from test_unified_db import BACKEND, ESTIMATE, app_for

PUBLIC_FIELDS = {"id", "display_name", "avatar_url", "city", "about", "created_at", "listings_count"}


@pytest.fixture
def client(tmp_path):
    with TestClient(app_for(tmp_path, real_rows=0)) as c:
        yield c


def register(c, email, **extra):
    res = c.post("/api/auth/register", json=dict(email=email, password=PASSWORD, **extra))
    assert res.status_code == 201, res.text
    return res.json()


def publish(c, headers, price=60000, **extra):
    res = c.post("/api/listings", json=ESTIMATE | {"price": price} | extra, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def test_public_profile_has_no_email(client):
    me = register(client, "anna@example.com", display_name="Анна К.")
    h = auth(client, "anna@example.com")
    client.patch("/api/users/me", json={"city": "Бишкек", "about": "Продаю технику"}, headers=h)
    publish(client, h)
    body = client.get(f"/api/sellers/{me['id']}").json()
    assert set(body) == PUBLIC_FIELDS
    assert body["display_name"] == "Анна К." and body["city"] == "Бишкек"
    assert body["about"] == "Продаю технику" and body["listings_count"] == 1
    assert "anna" not in str(body).lower()  # not even part of the email


def test_default_name_is_not_taken_from_email(client):
    me = register(client, "secret.name@example.com")
    body = client.get(f"/api/sellers/{me['id']}").json()
    assert body["display_name"] == "Продавец"


def test_my_profile_needs_a_token(client):
    assert client.get("/api/users/me").status_code == 401
    assert client.patch("/api/users/me", json={"city": "Ош"}).status_code == 401
    bad = {"Authorization": "Bearer not-a-token"}
    assert client.patch("/api/users/me", json={"city": "Ош"}, headers=bad).status_code == 401


def test_patch_changes_only_my_profile(client):
    other = register(client, "other@example.com", display_name="Другой")
    register(client, "me@example.com", display_name="Я сам")
    h = auth(client, "me@example.com")
    res = client.patch("/api/users/me", json={"display_name": "  Илья М.  "}, headers=h)
    assert res.status_code == 200
    body = res.json()
    assert body["display_name"] == "Илья М." and body["email"] == "me@example.com"
    assert body["city"] == "" and body["about"] == ""  # fields left out stay as they were
    # No way to name someone else: an id in the body is rejected, the other profile is unchanged.
    sneaky = {"id": other["id"], "display_name": "Взлом"}
    assert client.patch("/api/users/me", json=sneaky, headers=h).status_code == 422
    assert client.get(f"/api/sellers/{other['id']}").json()["display_name"] == "Другой"
    me = client.get("/api/users/me", headers=h).json()
    assert me["display_name"] == "Илья М." and me["email"] == "me@example.com"


@pytest.mark.parametrize(
    "change",
    [
        {"display_name": "А"},
        {"display_name": "   "},
        {"display_name": "x" * 51},
        {"city": "x" * 51},
        {"about": "x" * 301},
        {"email": "new@example.com"},
        {"display_name": None, "city": 5},
    ],
)
def test_profile_validation(client, change):
    h = auth(client)
    assert client.patch("/api/users/me", json=change, headers=h).status_code == 422


def test_profile_limits_are_inclusive(client):
    h = auth(client)
    ok = {"display_name": "Ян", "city": "x" * 50, "about": "x" * 300}
    assert client.patch("/api/users/me", json=ok, headers=h).status_code == 200
    assert client.patch("/api/users/me", json={"city": "", "about": ""}, headers=h).status_code == 200


def test_register_validates_display_name(client):
    for name in ["А", "x" * 51]:
        res = client.post(
            "/api/auth/register",
            json=dict(email="n@example.com", password=PASSWORD, display_name=name),
        )
        assert res.status_code == 422


def test_unknown_seller(client):
    assert client.get(f"/api/sellers/{uuid4()}").status_code == 404
    assert client.get("/api/sellers/not-a-uuid").status_code == 422


def test_owner_filter(client):
    a = register(client, "a@example.com", display_name="Продавец А")
    register(client, "b@example.com", display_name="Продавец Б")
    ha, hb = auth(client, "a@example.com"), auth(client, "b@example.com")
    cheap = publish(client, ha, 40000, title="iPhone 15 Pro Max 256 синий")
    publish(client, ha, 60000)
    publish(client, hb, 40000)
    mine = client.get(f"/api/listings?owner_id={a['id']}").json()
    assert len(mine) == 2 and {x["owner_id"] for x in mine} == {a["id"]}
    # owner_id works together with q, label, limit and offset.
    assert [x["id"] for x in client.get(f"/api/listings?owner_id={a['id']}&q=синий").json()] == [cheap["id"]]
    below = client.get(f"/api/listings?owner_id={a['id']}&label=below_market").json()
    assert [x["id"] for x in below] == [cheap["id"]]
    assert len(client.get(f"/api/listings?owner_id={a['id']}&limit=1&offset=1").json()) == 1
    assert client.get(f"/api/listings?owner_id={uuid4()}").json() == []
    assert client.get("/api/listings?owner_id=nope").status_code == 422


def test_listings_carry_only_public_seller_fields(client):
    me = register(client, "seller@example.com", display_name="Анна К.")
    h = auth(client)
    client.patch("/api/users/me", json={"city": "Бишкек", "about": "длинный текст"}, headers=h)
    created = publish(client, h)
    expected = {"id": me["id"], "display_name": "Анна К.", "city": "Бишкек", "avatar_url": ""}
    assert created["seller"] == expected
    assert client.get("/api/listings").json()[0]["seller"] == expected
    assert client.get(f"/api/listings/{created['id']}").json()["seller"] == expected


def test_seeded_listing_has_no_seller(client, tmp_path):
    _, sessions = open_database(f"sqlite:///{tmp_path / 'app.db'}")
    with sessions() as session:
        seeded = session.scalar(select(ListingRow.id).where(ListingRow.source == "synthetic"))
    assert client.get(f"/api/listings/{seeded}").json()["seller"] is None


def test_migration_gives_existing_users_a_neutral_name(tmp_path):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "0003_photos")
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at) "
                "VALUES ('0f0e0d0c0b0a49088776655443322110', 'ivan.petrov@example.com', 'h', "
                "'2026-12-01 10:00:00')"
            )
        )
    command.upgrade(config, "head")
    with engine.connect() as conn:
        row = conn.execute(text("SELECT display_name, city, about FROM users")).one()
    assert tuple(row) == ("Продавец", "", "")


PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 20


def upload_png(c, headers):
    res = c.post("/api/photos", files={"file": ("a.png", PNG, "image/png")}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["photo_url"]


def test_avatar_is_my_own_photo_and_shows_on_cards(client):
    me = register(client, "ava@example.com", display_name="Ава")
    h = auth(client, "ava@example.com")
    url = upload_png(client, h)
    res = client.patch("/api/users/me", json={"avatar_url": url}, headers=h)
    assert res.status_code == 200 and res.json()["avatar_url"] == url
    publish(client, h)
    assert client.get(f"/api/sellers/{me['id']}").json()["avatar_url"] == url
    card = client.get("/api/listings").json()[0]
    assert card["seller"]["avatar_url"] == url
    assert client.post("/api/auth/login", json={"email": "ava@example.com", "password": PASSWORD}).json()["user"]["avatar_url"] == url
    # an empty string removes it
    assert client.patch("/api/users/me", json={"avatar_url": ""}, headers=h).json()["avatar_url"] == ""


def test_avatar_cannot_be_someone_elses_or_a_foreign_url(client):
    register(client, "owner@example.com", display_name="Владелец")
    register(client, "thief@example.com", display_name="Другой")
    foreign = upload_png(client, auth(client, "owner@example.com"))
    h = auth(client, "thief@example.com")
    res = client.patch("/api/users/me", json={"avatar_url": foreign}, headers=h)
    assert res.status_code == 422
    assert "Фото для аватара не найдено" in res.json()["detail"]
    missing = f"/api/photos/{uuid4()}.png"
    assert client.patch("/api/users/me", json={"avatar_url": missing}, headers=h).status_code == 422
    for bad in ["https://evil.example/a.png", "javascript:alert(1)", "/api/photos/../x.png"]:
        assert client.patch("/api/users/me", json={"avatar_url": bad}, headers=h).status_code == 422
    assert client.get("/api/users/me", headers=h).json()["avatar_url"] == ""
