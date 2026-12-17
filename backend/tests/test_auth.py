from datetime import timedelta
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.domain.entities import Listing
from app.domain.value_objects import Condition, ListingSource
from app.main import create_app
from app.infrastructure.auth.attempts import InMemoryLoginAttempts
from app.infrastructure.auth.passwords import ScryptPasswordHasher
from app.infrastructure.auth.tokens import JwtTokenService
from helpers import PASSWORD, auth

ITEM = dict(category="Смартфоны", brand="Apple", condition="used", title="iPhone", price=8000)


@pytest.fixture
def c():
    with TestClient(create_app(Settings(estimator="stub", jwt_secret="test-secret-0123456789abcdef0123456789"))) as client:
        yield client


def login(c, email, password=PASSWORD):
    return c.post("/api/auth/login", json=dict(email=email, password=password))


# Registration


def test_register_normalizes_email_and_hides_password(c):
    r = c.post("/api/auth/register", json=dict(email="  Seller@Example.COM ", password=PASSWORD))
    assert r.status_code == 201
    assert r.json()["email"] == "seller@example.com"
    # The email goes back only to its owner; the public name defaults to «Продавец», not the email.
    assert set(r.json()) == {"id", "email", "display_name", "avatar_url", "email_verified"}
    assert r.json()["email_verified"] is False
    assert r.json()["display_name"] == "Продавец"
    assert login(c, "SELLER@example.com").status_code == 200


@pytest.mark.parametrize(
    "email,password,status",
    [("not-an-email", PASSWORD, 422), ("a@b", PASSWORD, 422), ("ok@example.com", "short7!", 422)],
)
def test_register_validates_email_and_password_length(c, email, password, status):
    r = c.post("/api/auth/register", json=dict(email=email, password=password))
    assert r.status_code == status


def test_register_rejects_duplicate_email(c):
    body = dict(email="dup@example.com", password=PASSWORD)
    assert c.post("/api/auth/register", json=body).status_code == 201
    assert c.post("/api/auth/register", json=body | {"email": "DUP@example.com"}).status_code == 409


# Login


def test_login_does_not_reveal_whether_email_exists(c):
    auth(c, "known@example.com")
    wrong_password = login(c, "known@example.com", "wrong-password")
    unknown_email = login(c, "unknown@example.com", "wrong-password")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_login_is_blocked_after_five_failures(c):
    auth(c, "target@example.com")
    for _ in range(5):
        assert login(c, "target@example.com", "guess-1234").status_code == 401
    blocked = login(c, "target@example.com")
    assert blocked.status_code == 429


def test_login_attempt_window_expires():
    now = [0.0]
    attempts = InMemoryLoginAttempts(limit=2, window=60, clock=lambda: now[0])
    attempts.failed("k"), attempts.failed("k")
    assert attempts.blocked("k")
    now[0] = 61
    assert not attempts.blocked("k")
    attempts.failed("k"), attempts.reset("k")
    assert not attempts.blocked("k")


# Tokens


def test_me_requires_valid_token(c):
    h = auth(c, "me@example.com")
    assert c.get("/api/auth/me", headers=h).json()["email"] == "me@example.com"
    assert c.get("/api/auth/me").status_code == 401
    assert c.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    forged = JwtTokenService("another-secret-0123456789abcdef01234567").issue(uuid4())
    assert c.get("/api/auth/me", headers={"Authorization": "Bearer " + forged}).status_code == 401


def test_expired_token_is_rejected():
    tokens = JwtTokenService("s" * 32, lifetime=timedelta(seconds=-1))
    assert tokens.verify(tokens.issue(uuid4())) is None
    fresh = JwtTokenService("s" * 32)
    user_id = uuid4()
    assert fresh.verify(fresh.issue(user_id)) == user_id


def test_password_hashes_are_salted_and_verified():
    hasher = ScryptPasswordHasher()
    first, second = hasher.hash(PASSWORD), hasher.hash(PASSWORD)
    assert first != second and PASSWORD not in first
    assert hasher.verify(PASSWORD, first)
    assert not hasher.verify("wrong-password", first)
    assert not hasher.verify(PASSWORD, "garbage")


def test_jwt_secret_is_required_outside_development():
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        create_app(Settings(app_env="production"))
    with pytest.raises(RuntimeError, match="too short"):
        create_app(Settings(app_env="production", jwt_secret="short"))
    create_app(Settings(app_env="production", jwt_secret="x" * 32))


# Listings access rules


def test_feed_and_estimate_are_public(c):
    assert c.get("/api/listings").status_code == 200
    draft = {k: v for k, v in ITEM.items() if k != "price"}
    assert c.post("/api/estimate", json=draft).status_code == 200


def test_create_requires_login_and_owner_comes_from_token(c):
    assert c.post("/api/listings", json=ITEM).status_code == 401
    h = auth(c, "owner@example.com")
    me = c.get("/api/auth/me", headers=h).json()
    forged = c.post("/api/listings", json=ITEM | {"owner_id": str(uuid4())}, headers=h)
    assert forged.status_code == 422
    row = c.post("/api/listings", json=ITEM, headers=h).json()
    assert row["owner_id"] == me["id"]


def test_only_owner_can_delete(c):
    owner, other = auth(c, "owner@example.com"), auth(c, "other@example.com")
    row = c.post("/api/listings", json=ITEM, headers=owner).json()
    url = "/api/listings/" + row["id"]
    assert c.delete(url).status_code == 401
    assert c.delete(url, headers=other).status_code == 404
    assert [r["id"] for r in c.get("/api/listings").json()] == [row["id"]]
    assert c.delete("/api/listings/" + str(uuid4()), headers=owner).status_code == 404
    assert c.delete(url, headers=owner).status_code == 204
    assert c.get("/api/listings").json() == []


def test_listing_without_owner_cannot_be_deleted(c):
    seeded = Listing(
        "Смартфоны", "Apple", Condition.USED, "Seed", 9000, source=ListingSource.SYNTHETIC
    )
    c.app.state.cases.create.repo.add(seeded)
    h = auth(c, "anyone@example.com")
    assert c.delete(f"/api/listings/{seeded.id}", headers=h).status_code == 404
    assert c.get("/api/listings").json()[0]["owner_id"] is None


def test_cors_preflight_allows_authorization_header(monkeypatch):
    origin = "https://demo.vercel.app"
    settings = Settings(estimator="stub", frontend_url=origin)
    with TestClient(create_app(settings)) as client:
        r = client.options(
            "/api/listings",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert r.status_code == 200
        assert "authorization" in r.headers["access-control-allow-headers"].lower()
