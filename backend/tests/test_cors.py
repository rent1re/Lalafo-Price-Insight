"""The deployed frontend (Vercel) calls the API (Render) from another origin."""

import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app

SITE = "https://lalafo-price-insight.vercel.app"
SECRET = "test-secret-0123456789abcdef0123456789"
PREFLIGHT = {
    "Origin": SITE,
    "Access-Control-Request-Method": "POST",
    "Access-Control-Request-Headers": "content-type,authorization",
}


def client(frontend_url: str) -> TestClient:
    return TestClient(
        create_app(Settings(frontend_url=frontend_url, app_env="production", jwt_secret=SECRET))
    )


@pytest.mark.parametrize(
    "value",
    [
        SITE,
        SITE + "/",
        "lalafo-price-insight.vercel.app",  # pasted without https://
        " HTTPS://Lalafo-Price-Insight.vercel.app/feed ",
        "http://localhost:5173, " + SITE,
    ],
)
def test_frontend_url_paste_variants_give_the_exact_origin(value):
    assert SITE in Settings(frontend_url=value).cors_origins


def test_register_preflight_allows_the_site():
    with client(SITE) as c:
        r = c.options("/api/auth/register", headers=PREFLIGHT)
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == SITE
    assert "POST" in r.headers["access-control-allow-methods"]
    allowed = r.headers["access-control-allow-headers"].lower()
    assert "content-type" in allowed and "authorization" in allowed


def test_register_and_login_over_http_from_the_site():
    body = {"email": "Seller@Example.com", "password": "correct-horse-9"}
    with client(SITE + "/") as c:
        r = c.post("/api/auth/register", json=body, headers={"Origin": SITE})
        assert r.status_code == 201, r.text
        assert r.headers["access-control-allow-origin"] == SITE
        assert r.json()["email"] == "seller@example.com"
        r = c.post("/api/auth/login", json=body, headers={"Origin": SITE})
        assert r.status_code == 200 and r.headers["access-control-allow-origin"] == SITE
        token = r.json()["access_token"]
        me = c.get("/api/auth/me", headers={"Origin": SITE, "Authorization": f"Bearer {token}"})
        assert me.status_code == 200 and me.json()["email"] == "seller@example.com"
        # Errors must reach the browser too, or it reports «Failed to fetch».
        again = c.post("/api/auth/register", json=body, headers={"Origin": SITE})
        assert again.status_code == 409
        assert again.headers["access-control-allow-origin"] == SITE


def test_other_origins_are_refused():
    with client(SITE) as c:
        r = c.options("/api/auth/register", headers=PREFLIGHT | {"Origin": "https://evil.example"})
    assert r.status_code == 400
    assert "access-control-allow-origin" not in r.headers
