import ast
import base64
import json
import os
import re
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.infrastructure.db.session import open_database
from app.main import create_app
from helpers import PASSWORD, auth

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_SRC = ROOT / "frontend" / "src"
BACKEND_APP = ROOT / "backend" / "app"


def _seg(marker: int, payload: bytes) -> bytes:
    return bytes([0xFF, marker]) + (len(payload) + 2).to_bytes(2, "big") + payload


def _jpeg_with_secret_exif(secret: bytes = b"GPS-SECRET-LOC") -> bytes:
    jfif = _seg(0xE0, b"JFIF\x00\x01\x01")
    app1 = _seg(0xE1, b"Exif\x00\x00" + secret)
    com = _seg(0xFE, b"SecretComment")
    scan = _seg(0xDA, b"\x00" * 10) + b"image-data\xff\xd9"
    return b"\xff\xd8" + jfif + app1 + com + _seg(0xDB, b"\x00" * 65) + scan


def _png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 20


@pytest.fixture()
def client(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'sec.db'}"
    with TestClient(
        create_app(
            Settings(
                estimator="baseline",
                database_url=db_url,
                jwt_secret="sec-test-jwt-secret-0123456789abcdef012345",
            )
        )
    ) as c:
        yield c


# 1. SQL Injection & LIKE Wildcard Injection


@pytest.mark.parametrize(
    "payload",
    [
        "' OR '1'='1",
        "'; DROP TABLE listings; --",
        "' UNION SELECT id, email, password_hash FROM users --",
        "\" OR 1=1 --",
        "%",
        "_",
        "\\%",
    ],
)
def test_sqli_and_wildcard_search_do_not_leak_or_break_db(client, payload):
    h = auth(client, email="sqlcheck@example.com")
    r = client.post(
        "/api/listings",
        json=dict(
            category="Смартфоны",
            brand="Apple",
            condition="used",
            title="iPhone 15 Pro",
            description="Clean device",
            price=60000,
        ),
        headers=h,
    )
    assert r.status_code == 201
    res = client.get("/api/listings", params={"q": payload})
    assert res.status_code == 200
    assert res.json() == []
    assert len(client.get("/api/listings").json()) == 1


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Requires isolated PostgreSQL database")
def test_sqli_against_postgres_db():
    from test_unified_db import migrate

    db_url = os.environ["TEST_DATABASE_URL"]
    migrate(db_url)
    with TestClient(
        create_app(Settings(estimator="stub", database_url=db_url, jwt_secret="pg-sec-" + "a" * 32))
    ) as c:
        h = auth(c, email="pgsec@example.com")
        c.post(
            "/api/listings",
            json=dict(category="Смартфоны", brand="Apple", condition="used", title="PG Phone", price=40000),
            headers=h,
        )
        for p in ("' OR '1'='1", "'; DROP TABLE users; --", "%", "_"):
            res = c.get("/api/listings", params={"q": p})
            assert res.status_code == 200 and res.json() == []
        assert len(c.get("/api/listings").json()) >= 1


@pytest.mark.parametrize(
    "bad_email",
    ["admin'--@example.com", "' OR 1=1 --", "a@b.kg' OR '1'='1"],
)
def test_sqli_in_auth_endpoints_rejected(client, bad_email):
    assert client.post("/api/auth/login", json={"email": bad_email, "password": PASSWORD}).status_code == 401
    reg = client.post("/api/auth/register", json={"email": bad_email, "password": PASSWORD})
    assert reg.status_code in (201, 422)
    auth(client, email="real-owner@example.com")
    assert client.post("/api/auth/login", json={"email": "' OR '1'='1", "password": "wrong"}).status_code == 401


@pytest.mark.parametrize("bad_id", ["not-a-uuid", "1 OR 1=1", "../etc/passwd"])
def test_invalid_uuid_rejected_before_query(client, bad_id):
    assert client.get(f"/api/listings/{bad_id}").status_code in (404, 422)
    assert client.get(f"/api/sellers/{bad_id}").status_code in (404, 422)
    h = auth(client, email="uuid@example.com")
    assert client.delete(f"/api/listings/{bad_id}", headers=h).status_code in (404, 422)


# 2. JWT Forgery, Alg=None, Password Security & Brute-Force


def test_jwt_forged_alg_none_expired_and_malformed_rejected(client):
    header = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').decode().rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"sub": str(uuid4()), "exp": 9999999999}).encode()).decode().rstrip("=")
    alg_none_token = f"{header}.{payload}."

    for token in (alg_none_token, "garbage", "a.b.c", ""):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        assert client.get("/api/auth/me", headers=headers).status_code == 401
        assert (
            client.post(
                "/api/listings",
                json=dict(category="Смартфоны", brand="Apple", condition="used", title="x", price=100),
                headers=headers,
            ).status_code
            == 401
        )


def test_production_fails_closed_without_strong_jwt_secret():
    with pytest.raises(RuntimeError):
        create_app(Settings(app_env="production", jwt_secret=""))
    with pytest.raises(RuntimeError):
        create_app(Settings(app_env="production", jwt_secret="too-short-secret"))


def test_bruteforce_lockout_normalizes_email_and_prevents_enumeration(client):
    auth(client, email="victim@example.com")
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    wrong = client.post("/api/auth/login", json={"email": "victim@example.com", "password": "wrong-password-1"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()

    for _ in range(4):
        assert (
            client.post("/api/auth/login", json={"email": "  VICTIM@EXAMPLE.COM ", "password": "wrong-password-1"}).status_code
            == 401
        )
    locked = client.post("/api/auth/login", json={"email": "Victim@Example.COM", "password": PASSWORD})
    assert locked.status_code == 429


def test_duplicate_email_case_insensitive_and_password_never_exposed(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'pw.db'}"
    with TestClient(create_app(Settings(estimator="stub", database_url=db_url))) as c:
        r1 = c.post("/api/auth/register", json={"email": "Case@Example.com", "password": PASSWORD})
        assert r1.status_code == 201
        assert "password" not in json.dumps(r1.json()).lower()
        r2 = c.post("/api/auth/register", json={"email": "case@example.com", "password": PASSWORD})
        assert r2.status_code == 409

    engine, sessions = open_database(db_url)
    try:
        with sessions() as s:
            from sqlalchemy import text

            rows = s.execute(text("SELECT email, password_hash FROM users")).all()
            assert len(rows) == 1
            assert rows[0][0] == "case@example.com"
            assert rows[0][1].startswith("scrypt$")
            assert PASSWORD not in rows[0][1]
    finally:
        engine.dispose()


# 3. IDOR, Privacy, Authorization & Mass Assignment


def test_idor_delete_mass_assignment_and_public_seller_privacy(client):
    alice_h = auth(client, email="alice-sec@example.com")
    bob_h = auth(client, email="bob-sec@example.com")

    for extra in (
        {"owner_id": str(uuid4())},
        {"source": "synthetic"},
        {"market_price": 1},
        {"label": "below_market"},
    ):
        r = client.post(
            "/api/listings",
            json=dict(category="Смартфоны", brand="Apple", condition="used", title="Phone", price=50000) | extra,
            headers=alice_h,
        )
        assert r.status_code == 422

    # Profile mass assignment & SSRF avatar_url rejection
    assert client.patch("/api/users/me", json={"email": "hacked@evil.example"}, headers=alice_h).status_code == 422
    assert client.patch("/api/users/me", json={"avatar_url": "https://evil.example/a.png"}, headers=alice_h).status_code == 422

    # Bob cannot hijack Alice's uploaded photo as his avatar
    alice_photo = client.post(
        "/api/photos",
        files={"file": ("a.png", _png_bytes(), "image/png")},
        headers=alice_h,
    ).json()["photo_url"]
    assert client.patch("/api/users/me", json={"avatar_url": alice_photo}, headers=bob_h).status_code == 422

    created = client.post(
        "/api/listings",
        json=dict(category="Смартфоны", brand="Apple", condition="used", title="Alice Phone", price=50000),
        headers=alice_h,
    ).json()
    lid = created["id"]
    seller_id = created["owner_id"]

    # Public seller endpoint never exposes email or password
    seller_resp = client.get(f"/api/sellers/{seller_id}")
    assert seller_resp.status_code == 200
    body_dump = json.dumps(seller_resp.json()).lower()
    assert "alice-sec@example.com" not in body_dump
    assert "email" not in seller_resp.json()
    assert "password" not in body_dump

    assert client.delete(f"/api/listings/{lid}", headers=bob_h).status_code == 404
    assert client.get(f"/api/listings/{lid}", headers=bob_h).json()["is_owner"] is False
    assert client.delete(f"/api/listings/{uuid4()}", headers=bob_h).status_code == 404
    assert client.get(f"/api/listings/{lid}").status_code == 200


# 4. XSS & Static SAST Checks (Frontend + Backend)


def test_html_tag_payloads_served_as_json_not_html(client):
    h = auth(client, email="xss@example.com")
    markup = "<div>probe</div><img src=x>"
    res = client.post(
        "/api/listings",
        json=dict(category="Смартфоны", brand="Apple", condition="used", title=markup, description=markup, price=50000),
        headers=h,
    )
    assert res.status_code == 201
    assert res.headers["content-type"].startswith("application/json")
    detail = client.get(f"/api/listings/{res.json()['id']}")
    assert detail.headers["content-type"].startswith("application/json")


def test_frontend_has_no_xss_or_code_eval_sinks():
    ts_files = list(FRONTEND_SRC.rglob("*.ts")) + list(FRONTEND_SRC.rglob("*.tsx"))
    assert ts_files
    dangerous = re.compile(
        r"dangerouslySetInnerHTML|\binnerHTML\b|\bouterHTML\b|document\.write|\beval\s*\(|new\s+Function\s*\("
    )
    for file in ts_files:
        text = file.read_text(encoding="utf-8")
        assert not dangerous.search(text), f"Unsafe DOM/JS sink in {file}"


def test_backend_ast_has_no_command_eval_or_raw_text_sql():
    forbidden_calls = {"eval", "exec", "compile", "system"}
    for py_file in BACKEND_APP.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in forbidden_calls:
                    pytest.fail(f"Forbidden call {node.func.id} in {py_file}")
                if isinstance(node.func, ast.Attribute):
                    if node.func.attr in ("system", "popen", "loads"):
                        pytest.fail(f"Forbidden method {node.func.attr} in {py_file}")
                    if node.func.attr in ("run", "Popen", "call") and any(
                        kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                        for kw in node.keywords
                    ):
                        pytest.fail(f"shell=True subprocess in {py_file}")
                    if node.func.attr == "text" and isinstance(node.func.value, ast.Name) and node.func.value.id == "sa":
                        pytest.fail(f"Raw SQL sa.text in {py_file}")


# 5. File Upload Security, EXIF Stripping, SSRF photo_url & Path Traversal


@pytest.mark.parametrize(
    "payload",
    [
        b"<!doctype html><p>not-an-image</p>",
        b"<svg xmlns='http://www.w3.org/2000/svg'><circle r='10'/></svg>",
        b"%PDF-1.7\nfake-pdf-payload",
        b"\x7fELF-fake-binary-header",
        b"",
    ],
)
def test_upload_rejects_spoofed_non_image_bytes(client, payload):
    h = auth(client, email="uploadsec@example.com")
    r = client.post(
        "/api/photos",
        files={"file": ("photo.jpg", payload, "image/jpeg")},
        headers=h,
    )
    assert r.status_code == 422


def test_upload_strips_exif_sets_nosniff_and_rejects_oversize_and_traversal(client):
    h = auth(client, email="exif@example.com")
    up = client.post(
        "/api/photos",
        files={"file": ("photo.jpg", _jpeg_with_secret_exif(), "image/jpeg")},
        headers=h,
    )
    assert up.status_code == 201
    photo_url = up.json()["photo_url"]

    served = client.get(photo_url)
    assert served.status_code == 200
    assert served.headers.get("x-content-type-options") == "nosniff"
    assert b"GPS-SECRET-LOC" not in served.content
    assert b"SecretComment" not in served.content

    oversize = client.post(
        "/api/photos",
        files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + b"A" * 1_000_005, "image/png")},
        headers=h,
    )
    assert oversize.status_code == 422

    for bad_path in ("../../etc/passwd", "%2e%2e%2fmain.py", "00000000-0000-0000-0000-000000000000.svg"):
        assert client.get(f"/api/photos/{bad_path}").status_code == 404

    for bad_photo_url in (
        "http://169.254.169.254/latest/meta-data",
        "javascript:void(0)",
        "/api/photos/../../etc/passwd",
        "https://evil.example/a.jpg",
    ):
        assert (
            client.post(
                "/api/listings",
                json=dict(
                    category="Смартфоны",
                    brand="Apple",
                    condition="used",
                    title="iPhone",
                    price=50000,
                    photo_url=bad_photo_url,
                ),
                headers=h,
            ).status_code
            == 422
        )


def test_upload_quota_blocks_more_than_50_photos(client):
    h = auth(client, email="quota@example.com")
    png = _png_bytes()
    for _ in range(50):
        assert client.post("/api/photos", files={"file": ("a.png", png, "image/png")}, headers=h).status_code == 201
    over = client.post("/api/photos", files={"file": ("a.png", png, "image/png")}, headers=h)
    assert over.status_code == 422


# 6. CORS & Boundary Validation


@pytest.mark.parametrize(
    "evil_origin",
    [
        "https://evil.example",
        "https://lalafo-price-insight.vercel.app.evil.com",
        "http://lalafo-price-insight.vercel.app",
        "null",
    ],
)
def test_cors_never_allows_untrusted_origin(evil_origin):
    with TestClient(
        create_app(Settings(estimator="stub", frontend_url="https://lalafo-price-insight.vercel.app"))
    ) as c:
        r = c.get("/api/health", headers={"Origin": evil_origin})
        assert "access-control-allow-origin" not in r.headers


@pytest.mark.parametrize("bad_price", [0, -100, 10**12 + 1, "1000", 12.5, True])
def test_invalid_or_overflow_prices_rejected(client, bad_price):
    h = auth(client, email="price@example.com")
    r = client.post(
        "/api/listings",
        json={"category": "Смартфоны", "brand": "Apple", "condition": "used", "title": "iPhone", "price": bad_price},
        headers=h,
    )
    assert r.status_code == 422
