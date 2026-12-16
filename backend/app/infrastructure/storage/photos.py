import re
from pathlib import Path
from uuid import uuid4
from app.application.ports import InvalidPhoto, PhotoStorage

MAX_PHOTO_BYTES = 5 * 1024 * 1024
SAFE_FILENAME = re.compile(r"^[0-9a-f-]{36}\.(jpg|png|webp)$")


def detect_extension(content: bytes) -> str:
    """Detect image extension from magic bytes, rejecting non-image payloads."""
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    raise InvalidPhoto("Поддерживаются только JPG, PNG или WebP")


class LocalPhotoStorage(PhotoStorage):
    """Stores validated listing photos on the local filesystem or Docker volume."""

    def __init__(self, root: Path):
        self.root = root.resolve()

    def save(self, content: bytes, content_type: str = "") -> str:
        if not content:
            raise InvalidPhoto("Пустой файл")
        if len(content) > MAX_PHOTO_BYTES:
            raise InvalidPhoto("Размер фото не должен превышать 5 МБ")
        ext = detect_extension(content)
        self.root.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid4()}.{ext}"
        (self.root / filename).write_bytes(content)
        return f"/api/photos/{filename}"

    def path(self, filename: str) -> Path | None:
        if not SAFE_FILENAME.match(filename):
            return None
        target = (self.root / filename).resolve()
        if target.parent != self.root or not target.is_file():
            return None
        return target
