"""Email confirmation: the link, its single use and lifetime, resending limits, the publish gate."""

import logging
import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.application.ports import EmailDeliveryFailed, EmailSender
from app.application.use_cases import verify_email
from app.config import Settings
from app.domain.entities import mask_email
from app.infrastructure.email.senders import BrevoEmailSender, ConsoleEmailSender
from app.main import create_app
from helpers import PASSWORD

SECRET = "test-secret-0123456789abcdef0123456789"
EMAIL = "Ivan.Petrov@Gmail.com"
LISTING = dict(category="Смартфоны", brand="Apple", condition="used",
               title="iPhone 13 128 ГБ", price=30000)


def make(tmp_path=None, required=False, sender=None):
    url = f"sqlite:///{tmp_path / 'v.db'}" if tmp_path else ""
    sender = sender or ConsoleEmailSender()
    settings = Settings(
        database_url=url,
        estimator="stub",
        jwt_secret=SECRET,
        app_url="https://site.example",
        email_verification_required=required,
    )
    return TestClient(create_app(settings, email_sender=sender)), sender


def register(c, email=EMAIL):
    r = c.post("/api/auth/register", json=dict(email=email, password=PASSWORD))
    assert r.status_code == 201, r.text
    return r.json()


def login(c, email=EMAIL):
    r = c.post("/api/auth/login", json=dict(email=email, password=PASSWORD))
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def last_token(sender):
    return re.search(r"verify-email\?token=([\w-]+)", sender.sent[-1][2]).group(1)


@pytest.fixture(params=["memory", "sqlite"])
def app(request, tmp_path):
    client, sender = make(tmp_path if request.param == "sqlite" else None)
    with client:
        yield client, sender


def test_registration_sends_a_link_and_the_link_signs_in(app):
    c, sender = app
    user = register(c)
    assert user["email_verified"] is False
    to, subject, body = sender.sent[-1]
    assert to == "ivan.petrov@gmail.com" and "Подтвердите почту" in subject
    assert "https://site.example/verify-email?token=" in body

    r = c.post("/api/auth/verify-email", json={"token": last_token(sender)})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["email_verified"] is True
    me = c.get("/api/auth/me", headers={"Authorization": "Bearer " + r.json()["access_token"]})
    assert me.json()["email_verified"] is True


def test_token_works_once(app):
    c, sender = app
    register(c)
    token = last_token(sender)
    assert c.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    again = c.post("/api/auth/verify-email", json={"token": token})
    assert again.status_code == 409 and again.json()["code"] == "token_used"


def test_unknown_token(app):
    c, _ = app
    r = c.post("/api/auth/verify-email", json={"token": "nope"})
    assert r.status_code == 400 and r.json()["code"] == "token_invalid"


def test_expired_token(app, monkeypatch):
    c, sender = app
    register(c)
    token = last_token(sender)
    later = datetime.now(timezone.utc) + verify_email.TOKEN_LIFETIME + timedelta(seconds=1)
    monkeypatch.setattr(verify_email, "_now", lambda: later)
    # VerifyEmail took the clock at start: rebuild it with the shifted one.
    cases = c.app.state.cases
    cases.verify_email.clock = lambda: later
    r = c.post("/api/auth/verify-email", json={"token": token})
    assert r.status_code == 410 and r.json()["code"] == "token_expired"


def test_only_the_hash_is_stored(tmp_path):
    client, sender = make(tmp_path)
    with client as c:
        register(c)
        token = last_token(sender)
    engine = create_engine(f"sqlite:///{tmp_path / 'v.db'}")
    with engine.connect() as conn:
        stored = conn.execute(text("SELECT token_hash FROM email_verifications")).scalar()
    assert stored == verify_email.hash_token(token) and token not in stored


def test_resend_is_limited_to_once_a_minute_and_five_an_hour(app):
    c, sender = app
    register(c)
    headers = login(c)
    cases = c.app.state.cases
    first = c.post("/api/auth/resend-verification", headers=headers)
    assert first.status_code == 429 and first.headers["retry-after"] == "60"  # sent at signup

    start = datetime.now(timezone.utc)
    for minute in range(1, 5):
        cases.send_verification.clock = lambda m=minute: start + timedelta(minutes=m, seconds=m)
        assert c.post("/api/auth/resend-verification", headers=headers).status_code == 202
    cases.send_verification.clock = lambda: start + timedelta(minutes=10)
    r = c.post("/api/auth/resend-verification", headers=headers)
    assert r.status_code == 429 and r.json()["code"] == "too_many_emails"
    assert len(sender.sent) == 5
    # Every new link works; the older ones stay valid until used or expired.
    assert c.post("/api/auth/verify-email", json={"token": last_token(sender)}).status_code == 200
    done = c.post("/api/auth/resend-verification", headers=headers)
    assert done.status_code == 409 and done.json()["code"] == "already_verified"


def test_resend_needs_a_token(app):
    c, _ = app
    assert c.post("/api/auth/resend-verification").status_code == 401


def test_publishing_is_open_while_the_flag_is_off(app):
    c, _ = app
    register(c)
    assert c.post("/api/listings", json=LISTING, headers=login(c)).status_code == 201


def test_unverified_user_cannot_publish_when_required(tmp_path):
    client, sender = make(tmp_path, required=True)
    with client as c:
        register(c)
        headers = login(c)  # login is allowed
        r = c.post("/api/listings", json=LISTING, headers=headers)
        assert r.status_code == 403 and r.json()["code"] == "email_not_verified"
        c.post("/api/auth/verify-email", json={"token": last_token(sender)})
        assert c.post("/api/listings", json=LISTING, headers=headers).status_code == 201
        health = c.get("/api/health").json()["features"]
        assert health["email_verification"] and health["email_verification_required"]


class Broken(EmailSender):
    def send(self, to, subject, text, html):
        raise EmailDeliveryFailed("provider down")


def test_failed_email_does_not_break_registration_and_is_logged_masked(tmp_path, caplog):
    client, _ = make(tmp_path, sender=Broken())
    with client as c, caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        register(c)
        assert c.post("/api/auth/resend-verification", headers=login(c)).status_code == 502
    assert "i***@gmail.com" in caplog.text
    assert "ivan.petrov" not in caplog.text.lower()


def test_console_sender_logs_only_the_mask(caplog):
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        ConsoleEmailSender().send("ivan@gmail.com", "S", "link", "<p>link</p>")
    assert "i***@gmail.com" in caplog.text and "ivan@" not in caplog.text


@pytest.mark.parametrize(
    ("email", "masked"),
    [("ivan@gmail.com", "i***@gmail.com"), ("a@b.kg", "a***@b.kg"), ("broken", "***")],
)
def test_mask_email(email, masked):
    assert mask_email(email) == masked


def test_public_seller_profile_has_no_email_or_verification(tmp_path):
    client, _ = make(tmp_path)
    with client as c:
        user = register(c)
        public = c.get(f"/api/sellers/{user['id']}").json()
    assert "email" not in public and "email_verified" not in public


def test_brevo_needs_key_and_sender():
    with pytest.raises(ValueError):
        BrevoEmailSender("", "from@example.com", "X")


def test_brevo_request(monkeypatch):
    seen = {}

    class Response:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(request, timeout, context=None):
        seen["url"], seen["headers"], seen["body"] = request.full_url, request.headers, request.data
        return Response()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    BrevoEmailSender("key-1", "from@example.com", "Lalafo").send("to@example.com", "S", "T", "<p>H</p>")
    assert seen["url"] == "https://api.brevo.com/v3/smtp/email"
    assert seen["headers"]["Api-key"] == "key-1"
    assert b'"to": [{"email": "to@example.com"}]' in seen["body"]


def test_migration_marks_existing_users_verified(tmp_path):
    from alembic import command
    from alembic.config import Config
    from pathlib import Path

    url = f"sqlite:///{tmp_path / 'm.db'}"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "0005_user_avatar")
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO users (id, email, password_hash, created_at) "
            "VALUES ('11111111111111111111111111111111', 'old@example.com', 'h', '2026-12-16 10:00:00')"
        ))
    command.upgrade(config, "head")
    with engine.connect() as conn:
        verified = conn.execute(text("SELECT email_verified_at FROM users")).scalar()
    assert verified is not None


def test_provider_choice(monkeypatch):
    from app.main import build_email_sender

    assert isinstance(build_email_sender(Settings(email_provider="console")), ConsoleEmailSender)
    with pytest.raises(ValueError):
        build_email_sender(Settings(email_provider="smtp"))
    assert not build_email_sender(Settings(app_env="production")).show_text
