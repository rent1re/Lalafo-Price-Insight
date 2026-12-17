"""Photo search vectors: computed on upload, stored next to the photo, backfilled, never fatal."""

import io
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.application.ports import EmbeddingFailed, ImageEmbedder
from app.application.use_cases.photo_vectors import BackfillPhotoVectors, IndexPhoto
from app.config import Settings
from app.infrastructure.db.photos import InMemoryPhotoStorage, InMemoryPhotoVectors
from app.infrastructure.vision.onnx_embedder import OnnxImageEmbedder, nearest
from app.main import build_embedder, create_app
from helpers import auth


def jpeg(colour, size=(64, 48)):
    buf = io.BytesIO()
    Image.new("RGB", size, colour).save(buf, "JPEG")
    return buf.getvalue()


class ColourEmbedder(ImageEmbedder):
    """Average colour as a unit float16 vector: enough to test the plumbing without a model."""

    def __init__(self):
        self.calls = 0

    def embed(self, content):
        import numpy as np

        self.calls += 1
        try:
            img = Image.open(io.BytesIO(content)).convert("RGB")
        except Exception:
            raise EmbeddingFailed("unreadable") from None
        v = np.asarray(img, dtype=np.float32).reshape(-1, 3).mean(0) + 1
        return (v / np.linalg.norm(v)).astype("<f2").tobytes()

    def nearest(self, query, vectors, top):
        return nearest(query, vectors, top)


def upload(c, content, headers):
    return c.post("/api/photos", files={"file": ("p.jpg", content, "image/jpeg")}, headers=headers)


@pytest.fixture(params=["memory", "sqlite"])
def client(request, tmp_path):
    url = f"sqlite:///{tmp_path / 'v.db'}" if request.param == "sqlite" else ""
    embedder = ColourEmbedder()
    with TestClient(create_app(Settings(estimator="stub", database_url=url), embedder=embedder)) as c:
        yield c, embedder


def test_upload_stores_a_vector(client):
    c, embedder = client
    res = upload(c, jpeg((200, 30, 30)), auth(c))
    assert res.status_code == 201
    vectors = c.app.state.photo_vectors.all()
    assert len(vectors) == 1 and len(next(iter(vectors.values()))) == 6  # 3 float16
    assert c.get("/api/health").json()["features"]["photo_search"] is True


def test_a_failed_vector_does_not_fail_the_upload(client, monkeypatch):
    c, embedder = client

    def broken(content):
        raise EmbeddingFailed("model down")

    monkeypatch.setattr(embedder, "embed", broken)
    assert upload(c, jpeg((10, 10, 10)), auth(c)).status_code == 201
    assert c.app.state.photo_vectors.all() == {}


def test_photo_search_is_off_by_default(tmp_path):
    with TestClient(create_app(Settings(estimator="stub"))) as c:
        assert upload(c, jpeg((1, 2, 3)), auth(c)).status_code == 201
        assert c.app.state.photo_vectors.all() == {}
        assert c.get("/api/health").json()["features"]["photo_search"] is False


def test_flag_without_a_model_keeps_search_off(tmp_path):
    settings = Settings(photo_search_enabled=True, photo_model=str(tmp_path / "missing.onnx"))
    assert build_embedder(settings) is None
    assert build_embedder(Settings()) is None


def test_backfill_indexes_old_photos_once_and_skips_broken_ones():
    from uuid import uuid4

    from app.application.dto import StoredPhoto

    photos = InMemoryPhotoStorage()
    owner = uuid4()
    for colour in [(255, 0, 0), (0, 255, 0)]:
        photos.add(StoredPhoto(uuid4(), owner, "image/jpeg", jpeg(colour)))
    photos.add(StoredPhoto(uuid4(), owner, "image/jpeg", b"not an image"))
    vectors = InMemoryPhotoVectors(photos)
    embedder = ColourEmbedder()
    backfill = BackfillPhotoVectors(IndexPhoto(photos, vectors, embedder), vectors, batch=1)
    assert backfill.execute() == {"indexed": 2, "failed": 1}
    calls = embedder.calls
    assert backfill.execute() == {"indexed": 0, "failed": 1}  # only the broken one is retried
    assert embedder.calls == calls + 1


def test_nearest_ranks_by_cosine():
    e = ColourEmbedder()
    red, green, orange = (e.embed(jpeg(c)) for c in [(250, 5, 5), (5, 250, 5), (250, 140, 5)])
    ranked = nearest(e.embed(jpeg((240, 10, 10))), {"r": red, "g": green, "o": orange}, 2)
    assert [i for i, _ in ranked] == ["r", "o"] and 0 <= ranked[-1][1] <= ranked[0][1] <= 1
    assert nearest(red, {}, 3) == []


def test_migration_adds_the_vector_column(tmp_path):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    url = f"sqlite:///{tmp_path / 'm.db'}"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")
    columns = {c["name"] for c in inspect(create_engine(url)).get_columns("photos")}
    assert "embedding" in columns


MODEL = os.getenv("PHOTO_MODEL", "")


@pytest.mark.skipif(not Path(MODEL or "-").is_file(), reason="PHOTO_MODEL not downloaded")
def test_onnx_embedder_on_the_real_model():
    e = OnnxImageEmbedder(Path(MODEL))
    v = e.embed(jpeg((200, 40, 40), (640, 480)))
    assert len(v) == 1280 * 2
    with pytest.raises(EmbeddingFailed):
        e.embed(b"broken")


def test_onnx_embedder_rejects_unreadable_files_before_loading_the_model(tmp_path):
    with pytest.raises(EmbeddingFailed):
        OnnxImageEmbedder(tmp_path / "missing.onnx").embed(b"broken")
