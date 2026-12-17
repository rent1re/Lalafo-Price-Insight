import re
from uuid import UUID, uuid4
from app.application.dto import StoredPhoto
from app.application.ports import InvalidPhoto, PhotoStorage

# The browser shrinks photos before upload (about 100-300 KB), so 1 MB is a generous cap
# that keeps the database small.
MAX_PHOTO_BYTES = 1_000_000
MAX_PHOTOS_PER_USER = 50
MEDIA_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
PHOTO_NAME = re.compile(r"^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.(jpg|png|webp)$")
# JPEG segments that carry metadata: APP1 (EXIF with GPS, XMP), APP13 (IPTC), comments.
JPEG_METADATA = {0xE1, 0xED, 0xFE}


def detect_extension(content: bytes) -> str:
    """The real image type by its signature: the file name and Content-Type are not trusted."""
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    raise InvalidPhoto("Поддерживаются только JPG, PNG или WebP")


def strip_jpeg_metadata(content: bytes) -> bytes:
    """Drop EXIF (camera, GPS location), XMP, IPTC and comments; keep the image data."""
    out, i = bytearray(content[:2]), 2
    while i + 4 <= len(content):
        if content[i] != 0xFF:
            raise InvalidPhoto("Повреждённый JPG")
        marker = content[i + 1]
        if marker == 0xDA:  # start of scan: the compressed image follows
            return bytes(out + content[i:])
        size = int.from_bytes(content[i + 2 : i + 4], "big")
        if size < 2 or i + 2 + size > len(content):
            raise InvalidPhoto("Повреждённый JPG")
        if marker not in JPEG_METADATA:
            out += content[i : i + 2 + size]
        i += 2 + size
    raise InvalidPhoto("Повреждённый JPG")


class UploadPhoto:
    """Checks and stores listing photos; serves them back by their public name."""

    def __init__(self, storage: PhotoStorage, index=None):
        # index: IndexPhoto when photo search is on, so new photos are searchable at once.
        self.storage, self.index = storage, index

    def save(self, owner_id: UUID, content: bytes) -> str:
        if not content:
            raise InvalidPhoto("Пустой файл")
        if len(content) > MAX_PHOTO_BYTES:
            raise InvalidPhoto("Фото больше 1 МБ, выберите другое")
        ext = detect_extension(content)
        if ext == "jpg":
            content = strip_jpeg_metadata(content)
        if self.storage.count(owner_id) >= MAX_PHOTOS_PER_USER:
            raise InvalidPhoto("Слишком много фото: не больше 50 на аккаунт")
        photo = StoredPhoto(uuid4(), owner_id, MEDIA_TYPES[ext], content)
        self.storage.add(photo)
        if self.index is not None:
            self.index.execute(photo.id, content)
        return f"/api/photos/{photo.id}.{ext}"

    def get(self, name: str) -> StoredPhoto | None:
        match = PHOTO_NAME.match(name)
        if not match:
            return None
        photo = self.storage.get(UUID(match.group(1)))
        if photo is None or photo.media_type != MEDIA_TYPES[match.group(2)]:
            return None
        return photo
