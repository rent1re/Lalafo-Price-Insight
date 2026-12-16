import io
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi.testclient import TestClient
from PIL import Image
from pywebpush import WebPushException
from app.application.dto import CreateListingDTO, NotificationType
from app.application.ports import AvatarStorage, EmailSender, Notifier
from app.application.use_cases.avatar import ManageAvatar
from app.application.use_cases.create_listing import CreateListing
from app.application.use_cases.estimate_price import EstimatePrice
from app.application.use_cases.list_listings import ListListings
from app.application.use_cases.notifications import ManageNotifications
from app.application.use_cases.verify_email import SendVerificationCode, VerifyEmail
from app.config import Settings
from app.domain.entities import (
    Listing,
    NotificationPreferences,
    PushSubscription,
    User,
)
from app.domain.services import PriceLabeler
from app.domain.value_objects import Condition
from app.infrastructure.db.memory import InMemoryListingRepository
from app.infrastructure.db.push import InMemoryPushSubscriptionRepository
from app.infrastructure.db.seed import StaticCategories
from app.infrastructure.db.users import InMemoryUserRepository
from app.infrastructure.db.verification import InMemoryVerificationCodeRepository
from app.infrastructure.email.sender import LogEmailSender
from app.infrastructure.ml.similar import RowsSimilarListings
from app.infrastructure.ml.stub_estimator import StubEstimator
from app.infrastructure.push.webpush import WebPushNotifier
from app.infrastructure.storage.avatars import process_avatar
from app.main import create_app


def _make_png(width: int = 400, height: int = 300) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (24, 140, 80)).save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_with_exif() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (600, 400), (120, 40, 10))
    exif = Image.Exif()
    exif[0x010F] = "GPSCamera"
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def _register_and_login(
    client: TestClient,
    email: str = "seller@example.com",
    password: str = "correct-horse-9",
) -> tuple[dict, dict[str, str]]:
    reg = client.post("/api/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201, reg.text
    tok = client.post("/api/auth/login", json={"email": email, "password": password})
    assert tok.status_code == 200, tok.text
    return reg.json(), {"Authorization": f"Bearer {tok.json()['access_token']}"}


class FakeAvatarStorage(AvatarStorage):
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def save(self, user_id: UUID, content: bytes) -> str:
        url = f"https://cdn.example/{user_id}/avatar.webp"
        self.files[url] = content
        return url

    def delete(self, avatar_url: str) -> None:
        self.deleted.append(avatar_url)
        self.files.pop(avatar_url, None)


class RecordingEmailSender(EmailSender):
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    def send_verification_code(self, email: str, code: str) -> None:
        self.sent.append((email, code))


class RecordingNotifier(Notifier):
    def __init__(self):
        self.events: list[tuple[UUID, NotificationType, str, str]] = []

    def send(self, subscription, event, title, body, url="/"):
        self.events.append((subscription.user_id, event, title, body))


# --- BE-H: Avatars ---


def test_avatar_validation_errors(tmp_path):
    with TestClient(create_app(Settings(estimator="stub", upload_dir=tmp_path))) as c:
        _, headers = _register_and_login(c)

        no_auth = c.put(
            "/api/users/me/avatar",
            files={"file": ("a.png", _make_png(), "image/png")},
        )
        assert no_auth.status_code == 401

        not_image = c.put(
            "/api/users/me/avatar",
            files={"file": ("evil.png", b"not-an-image", "image/png")},
            headers=headers,
        )
        assert not_image.status_code == 415

        too_large = c.put(
            "/api/users/me/avatar",
            files={"file": ("big.png", b"\x89PNG" + b"0" * (2 * 1024 * 1024 + 5), "image/png")},
            headers=headers,
        )
        assert too_large.status_code == 413


def test_avatar_resize_strips_exif_and_links_to_listings(tmp_path):
    processed = process_avatar(_make_jpeg_with_exif())
    with Image.open(io.BytesIO(processed)) as im:
        assert max(im.size) <= 256
        assert im.format == "WEBP"
        assert len(im.getexif()) == 0

    with TestClient(create_app(Settings(estimator="stub", upload_dir=tmp_path))) as c:
        _, headers = _register_and_login(c)
        up = c.put(
            "/api/users/me/avatar",
            files={"file": ("avatar.png", _make_png(), "image/png")},
            headers=headers,
        )
        assert up.status_code == 200
        avatar_url = up.json()["avatar_url"]
        assert avatar_url.startswith("/api/users/avatars/")

        me = c.get("/api/auth/me", headers=headers)
        assert me.status_code == 200 and me.json()["avatar_url"] == avatar_url

        created = c.post(
            "/api/listings",
            json={
                "category": "Смартфоны",
                "brand": "Apple",
                "condition": "used",
                "title": "iPhone 15",
                "price": 50000,
            },
            headers=headers,
        )
        assert created.status_code == 201
        assert created.json()["owner_avatar_url"] == avatar_url

        feed = c.get("/api/listings").json()
        assert feed[0]["owner_avatar_url"] == avatar_url

        fetched = c.get(avatar_url)
        assert fetched.status_code == 200

        deleted = c.delete("/api/users/me/avatar", headers=headers)
        assert deleted.status_code == 204
        assert c.get("/api/auth/me", headers=headers).json()["avatar_url"] == ""


def test_manage_avatar_uses_in_memory_fake():
    users = InMemoryUserRepository()
    user = users.add(User("a@b.kg", "hash"))
    fake = FakeAvatarStorage()
    uc = ManageAvatar(users, fake)

    updated = uc.upload(user, _make_png())
    assert updated.avatar_url.startswith("https://cdn.example/")
    uc.delete(updated)
    assert updated.avatar_url in fake.deleted
    assert users.get(user.id).avatar_url == ""


# --- BE-J: Email verification ---


def test_verification_code_lifecycle_limits_and_no_code_leak(caplog):
    users = InMemoryUserRepository()
    codes = InMemoryVerificationCodeRepository()
    alice = users.add(User("alice@example.com", "hash"))
    bob = users.add(User("bob@example.com", "hash"))
    sender = RecordingEmailSender()

    now = [datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)]
    send_uc = SendVerificationCode(codes, sender, "test-secret", clock=lambda: now[0])
    verify_uc = VerifyEmail(users, codes, "test-secret", clock=lambda: now[0])

    send_uc.send(alice, enforce_rate_limit=False)
    code = sender.sent[-1][1]
    assert len(code) == 6 and code.isdigit()

    # Cooldown (< 60s)
    from app.application.ports import (
        InvalidVerificationCode,
        TooManyCodeRequests,
        VerificationBlocked,
    )
    import pytest

    now[0] += timedelta(seconds=30)
    with pytest.raises(TooManyCodeRequests):
        send_uc.send(alice, enforce_rate_limit=True)

    # Foreign user cannot verify with Alice's code
    with pytest.raises(InvalidVerificationCode):
        verify_uc.execute(bob, code)

    # 5 wrong attempts then 6th is blocked
    for _ in range(5):
        with pytest.raises(InvalidVerificationCode):
            verify_uc.execute(alice, "000000")
    with pytest.raises(VerificationBlocked):
        verify_uc.execute(alice, code)

    # Expired code rejected; 5/hour resend limit enforced
    for _ in range(4):
        now[0] += timedelta(seconds=70)
        send_uc.send(alice, enforce_rate_limit=True)
    now[0] += timedelta(seconds=70)
    with pytest.raises(TooManyCodeRequests):
        send_uc.send(alice, enforce_rate_limit=True)

    now[0] += timedelta(minutes=20)
    with pytest.raises(InvalidVerificationCode):
        verify_uc.execute(alice, sender.sent[-1][1])

    # Fresh code verifies
    now[0] += timedelta(hours=1)
    send_uc.send(alice, enforce_rate_limit=True)
    verified = verify_uc.execute(alice, sender.sent[-1][1])
    assert verified.email_verified is True

    # Production LogEmailSender never leaks code
    with caplog.at_level(logging.INFO):
        LogEmailSender(is_development=False).send_verification_code("u@x.kg", "998877")
    assert "998877" not in caplog.text


def test_email_verification_http_and_require_flag(tmp_path):
    with TestClient(
        create_app(
            Settings(estimator="stub", upload_dir=tmp_path, require_email_verification=True)
        )
    ) as c:
        reg, headers = _register_and_login(c, "verify@example.com")
        assert reg["email_verified"] is False
        assert "code" not in reg

        blocked = c.post(
            "/api/listings",
            json={
                "category": "Смартфоны",
                "brand": "Apple",
                "condition": "used",
                "title": "iPhone",
                "price": 10000,
            },
            headers=headers,
        )
        assert blocked.status_code == 403 and blocked.json()["detail"] == "Подтвердите почту"

        r = c.post("/api/auth/resend-code", headers=headers)
        assert r.status_code in (200, 429)


# --- BE-K: Web Push notifications ---


def test_push_subscriptions_permissions_and_events():
    users = InMemoryUserRepository()
    alice = users.add(
        User(
            "alice@example.com",
            "hash",
            preferences=NotificationPreferences(
                notify_below_market=True,
                notify_overpriced=True,
                notify_email_verified=False,
                saved_category="Смартфоны",
            ),
        )
    )
    bob = users.add(User("bob@example.com", "hash"))
    subs = InMemoryPushSubscriptionRepository()
    notifier = RecordingNotifier()
    uc = ManageNotifications(users, subs, notifier)

    sub_alice = uc.subscribe(alice.id, "https://push.example/1", "p1", "a1")
    uc.subscribe(bob.id, "https://push.example/2", "p2", "a2")

    # Disabled type is not sent
    uc.notify_email_verified(alice)
    assert notifier.events == []

    # Matching below_market event calls Notifier
    deal = Listing(
        category="Смартфоны",
        brand="Apple",
        condition=Condition.USED,
        title="iPhone",
        price=1000,
        owner_id=bob.id,
    )
    uc.notify_below_market(deal, market_price=10000)
    assert len(notifier.events) == 1
    assert notifier.events[0][:2] == (alice.id, NotificationType.BELOW_MARKET)

    # Category filter skips unrelated listing
    other = Listing(
        category="Ноутбуки",
        brand="Apple",
        condition=Condition.USED,
        title="MacBook",
        price=1000,
        owner_id=bob.id,
    )
    notifier.events.clear()
    uc.notify_below_market(other, market_price=50000)
    assert notifier.events == []

    # Overpriced check notifies owner when enabled
    pricing = EstimatePrice(
        StubEstimator(), StaticCategories(), PriceLabeler(), similar=RowsSimilarListings([])
    )
    listings_repo = InMemoryListingRepository(users)
    CreateListing(listings_repo, pricing).execute(
        CreateListingDTO(
            category="Смартфоны",
            brand="Apple",
            condition=Condition.USED,
            title="Expensive",
            price=50000,
        ),
        alice.id,
    )
    sent = uc.notify_overpriced_listings(ListListings(listings_repo, pricing))
    assert sent == 1
    assert notifier.events[0][1] == NotificationType.OVERPRICED
    assert uc.unsubscribe(alice.id, sub_alice.endpoint) is True


def test_push_410_deletes_subscription_and_foreign_delete_404(tmp_path):
    class GoneResponse:
        status_code = 410

    subs = InMemoryPushSubscriptionRepository()
    sub = PushSubscription(
        user_id=UUID("00000000-0000-0000-0000-000000000001"),
        endpoint="https://push.example/gone",
        p256dh="p",
        auth="a",
    )
    subs.upsert(sub)
    wp = WebPushNotifier(subs, vapid_private_key="priv", vapid_claims_sub="mailto:a@b.kg")

    def boom(**kwargs):
        exc = WebPushException("Gone")
        exc.response = GoneResponse()
        raise exc

    import app.infrastructure.push.webpush as wp_mod

    orig = wp_mod.webpush
    wp_mod.webpush = boom
    try:
        wp.send(sub, NotificationType.BELOW_MARKET, "T", "B")
    finally:
        wp_mod.webpush = orig
    assert subs.list_for_user(sub.user_id) == []

    with TestClient(create_app(Settings(estimator="stub", upload_dir=tmp_path))) as c:
        _, h1 = _register_and_login(c, "u1@example.com")
        _, h2 = _register_and_login(c, "u2@example.com")

        s = c.post(
            "/api/push/subscriptions",
            json={
                "endpoint": "https://push.example/owned",
                "keys": {"p256dh": "k1", "auth": "k2"},
            },
            headers=h1,
        )
        assert s.status_code == 201

        foreign_del = c.request(
            "DELETE",
            "/api/push/subscriptions",
            json={"endpoint": "https://push.example/owned"},
            headers=h2,
        )
        assert foreign_del.status_code == 404
