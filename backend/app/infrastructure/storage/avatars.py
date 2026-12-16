from io import BytesIO
import re
from pathlib import Path
from uuid import UUID, uuid4
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image, ImageOps, UnidentifiedImageError
from app.application.ports import AvatarStorage, AvatarTooLarge, InvalidAvatarType

MAX_AVATAR_BYTES = 2 * 1024 * 1024
AVATAR_SIZE = (256, 256)
SAFE_AVATAR_FILE = re.compile(r"^[0-9a-f-]{36}\.webp$")


def _has_image_magic(content: bytes) -> bool:
    if content.startswith(b"\xff\xd8\xff"):
        return True
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return True
    return False


def process_avatar(content: bytes) -> bytes:
    """Validate size and magic bytes, resize to 256x256 WebP, and strip all EXIF."""
    if len(content) > MAX_AVATAR_BYTES:
        raise AvatarTooLarge("Размер аватара не должен превышать 2 МБ")
    if not content or not _has_image_magic(content):
        raise InvalidAvatarType("Поддерживаются только JPEG, PNG или WebP")
    try:
        with Image.open(BytesIO(content)) as opened:
            transposed = ImageOps.exif_transpose(opened)
            mode = "RGBA" if transposed.mode in ("RGBA", "LA", "P") else "RGB"
            converted = transposed.convert(mode)
            resized = ImageOps.fit(converted, AVATAR_SIZE)
            out = BytesIO()
            # Re-encoding without exif= drops all EXIF/GPS metadata.
            resized.save(out, format="WEBP", quality=85)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidAvatarType("Файл не является корректным изображением") from exc


class LocalAvatarStorage(AvatarStorage):
    """Filesystem fallback for dev/tests when external S3/R2 storage is not configured."""

    def __init__(self, root: Path):
        self.root = (root / "avatars").resolve()

    def save(self, user_id: UUID, content: bytes) -> str:
        processed = process_avatar(content)
        self.root.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid4()}.webp"
        (self.root / filename).write_bytes(processed)
        return f"/api/users/avatars/{filename}"

    def delete(self, avatar_url: str) -> None:
        if not avatar_url.startswith("/api/users/avatars/"):
            return
        filename = avatar_url.rsplit("/", 1)[-1]
        target = self.path(filename)
        if target is not None:
            target.unlink(missing_ok=True)

    def path(self, filename: str) -> Path | None:
        if not SAFE_AVATAR_FILE.match(filename):
            return None
        target = (self.root / filename).resolve()
        if target.parent != self.root or not target.is_file():
            return None
        return target


class S3AvatarStorage(AvatarStorage):
    """S3-compatible (Cloudflare R2 / AWS S3) avatar storage."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        public_url: str,
    ):
        self.bucket = bucket
        self.public_url = public_url.rstrip("/")
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url or None,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
        )

    def save(self, user_id: UUID, content: bytes) -> str:
        processed = process_avatar(content)
        key = f"avatars/{user_id}/{uuid4()}.webp"
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=processed,
            ContentType="image/webp",
        )
        return f"{self.public_url}/{key}" if self.public_url else f"/{key}"

    def delete(self, avatar_url: str) -> None:
        if not avatar_url:
            return
        key = avatar_url
        if self.public_url and avatar_url.startswith(self.public_url + "/"):
            key = avatar_url[len(self.public_url) + 1 :]
        elif avatar_url.startswith("/"):
            key = avatar_url.lstrip("/")
        if not key.startswith("avatars/"):
            return
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError):
            pass

    def path(self, filename: str) -> Path | None:
        return None
