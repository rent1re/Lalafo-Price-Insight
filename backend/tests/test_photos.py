from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from helpers import auth

PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
JPEG_HEADER = b"\xff\xd8\xff\xe0\x00\x10JFIF"


def test_photo_upload_requires_auth(tmp_path):
    settings = Settings(estimator="stub", upload_dir=tmp_path / "uploads")
    with TestClient(create_app(settings)) as c:
        res = c.post("/api/photos", files={"file": ("a.png", PNG_HEADER, "image/png")})
        assert res.status_code == 401


def test_photo_upload_serve_and_attach_to_listing(tmp_path):
    settings = Settings(
        estimator="stub",
        database_url=f"sqlite:///{tmp_path / 'db.sqlite'}",
        upload_dir=tmp_path / "uploads",
    )
    with TestClient(create_app(settings)) as c:
        h = auth(c)
        up = c.post("/api/photos", files={"file": ("phone.jpg", JPEG_HEADER, "image/jpeg")}, headers=h)
        assert up.status_code == 201
        photo_url = up.json()["photo_url"]
        assert photo_url.startswith("/api/photos/") and photo_url.endswith(".jpg")

        fetched = c.get(photo_url)
        assert fetched.status_code == 200
        assert fetched.content == JPEG_HEADER

        created = c.post(
            "/api/listings",
            json=dict(
                category="Смартфоны",
                brand="Apple",
                condition="used",
                title="iPhone 15",
                price=45000,
                photo_url=photo_url,
            ),
            headers=h,
        )
        assert created.status_code == 201
        assert created.json()["photo_url"] == photo_url
        feed = c.get("/api/listings").json()
        assert feed[0]["photo_url"] == photo_url


def test_photo_rejects_invalid_format_and_oversize(tmp_path):
    settings = Settings(estimator="stub", upload_dir=tmp_path / "uploads")
    with TestClient(create_app(settings)) as c:
        h = auth(c)
        bad_type = c.post("/api/photos", files={"file": ("bad.txt", b"hello world", "text/plain")}, headers=h)
        assert bad_type.status_code == 422

        too_big = c.post(
            "/api/photos",
            files={"file": ("big.png", PNG_HEADER + b"0" * (5 * 1024 * 1024), "image/png")},
            headers=h,
        )
        assert too_big.status_code == 422

        assert c.get("/api/photos/nonexistent.jpg").status_code == 404

        bad_listing = c.post(
            "/api/listings",
            json=dict(
                category="Смартфоны",
                brand="Apple",
                condition="used",
                title="iPhone 15",
                price=45000,
                photo_url="https://evil.example/x.jpg",
            ),
            headers=h,
        )
        assert bad_listing.status_code == 422
