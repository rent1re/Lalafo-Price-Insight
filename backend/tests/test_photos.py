import pytest
from fastapi.testclient import TestClient
from app.application.use_cases import upload_photo
from app.application.ports import InvalidPhoto
from app.application.use_cases.upload_photo import strip_jpeg_metadata
from app.config import Settings
from app.main import create_app
from helpers import auth

PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 20


def segment(marker: int, payload: bytes) -> bytes:
    return bytes([0xFF, marker]) + (len(payload) + 2).to_bytes(2, "big") + payload


SCAN = segment(0xDA, b"\x00" * 10) + b"image-data\xff\xd9"
JFIF = segment(0xE0, b"JFIF\x00\x01\x01")
EXIF = segment(0xE1, b"Exif\x00\x00GPS 42.87N 74.59E")
JPEG = b"\xff\xd8" + JFIF + EXIF + segment(0xDB, b"\x00" * 65) + SCAN
LISTING = dict(category="Смартфоны", brand="Apple", condition="used", title="iPhone 15", price=45000)


def app_with_db(tmp_path):
    db = f"sqlite:///{tmp_path / 'db.sqlite'}"
    return create_app(Settings(estimator="stub", database_url=db))


def upload(client, content, headers, name="phone.jpg", kind="image/jpeg"):
    return client.post("/api/photos", files={"file": (name, content, kind)}, headers=headers)


def test_photo_upload_requires_auth():
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        assert upload(c, PNG, {}, "a.png", "image/png").status_code == 401


def test_photo_is_stored_in_the_database_and_survives_a_restart(tmp_path):
    app = app_with_db(tmp_path)
    with TestClient(app) as c:
        h = auth(c)
        res = upload(c, JPEG, h)
        assert res.status_code == 201, res.text
        url = res.json()["photo_url"]
        assert url.startswith("/api/photos/") and url.endswith(".jpg")
        listing = c.post("/api/listings", json=LISTING | {"photo_url": url}, headers=h)
        assert listing.status_code == 201 and listing.json()["photo_url"] == url
        assert c.get("/api/listings").json()[0]["photo_url"] == url
    with TestClient(app) as c:  # a restart (or a Render deploy) keeps the photo
        photo = c.get(url)
        assert photo.status_code == 200
        assert photo.headers["content-type"] == "image/jpeg"
        assert photo.headers["x-content-type-options"] == "nosniff"
        assert b"GPS" not in photo.content and photo.content.endswith(SCAN)


def test_jpeg_metadata_is_stripped_and_image_data_kept():
    clean = strip_jpeg_metadata(JPEG)
    assert b"Exif" not in clean and b"GPS" not in clean
    assert clean.startswith(b"\xff\xd8" + JFIF) and clean.endswith(SCAN)
    with pytest.raises(InvalidPhoto):
        strip_jpeg_metadata(b"\xff\xd8" + b"\x00" * 10)


@pytest.mark.parametrize(
    "content, name, kind",
    [
        (b"hello world", "bad.txt", "text/plain"),
        (b"hello world", "fake.jpg", "image/jpeg"),  # the signature decides, not the name
        (b"", "empty.png", "image/png"),
        (PNG + b"0" * upload_photo.MAX_PHOTO_BYTES, "big.png", "image/png"),
        (b"\xff\xd8\xff\x00", "broken.jpg", "image/jpeg"),
    ],
)
def test_invalid_photos_are_rejected(content, name, kind):
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        res = upload(c, content, auth(c), name, kind)
        assert res.status_code == 422, res.text


def test_photo_count_per_user_is_limited(monkeypatch):
    monkeypatch.setattr(upload_photo, "MAX_PHOTOS_PER_USER", 2)
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        h = auth(c)
        assert [upload(c, PNG, h, "a.png", "image/png").status_code for _ in range(3)] == [201, 201, 422]
        other = auth(c, email="other@example.com")
        assert upload(c, PNG, other, "a.png", "image/png").status_code == 201


@pytest.mark.parametrize(
    "name",
    [
        "nonexistent.jpg",
        "..%2F..%2Fetc%2Fpasswd",
        "00000000-0000-0000-0000-000000000000.jpg",
        "00000000-0000-0000-0000-000000000000.JPG",
    ],
)
def test_unknown_photo_names_give_404(name):
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        assert c.get(f"/api/photos/{name}").status_code == 404


def test_photo_is_served_only_under_its_real_type():
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        url = upload(c, PNG, auth(c), "a.png", "image/png").json()["photo_url"]
        assert c.get(url).status_code == 200
        assert c.get(url.replace(".png", ".jpg")).status_code == 404


def test_listing_accepts_only_our_photo_urls():
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        bad = LISTING | {"photo_url": "https://evil.example/x.jpg"}
        assert c.post("/api/listings", json=bad, headers=auth(c)).status_code == 422
