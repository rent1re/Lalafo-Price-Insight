from pathlib import Path
from app.application.ports import PhotoStorage


class UploadPhoto:
    """Validate and store a single listing photo, or resolve a stored photo path."""

    def __init__(self, storage: PhotoStorage):
        self.storage = storage

    def save(self, content: bytes, content_type: str = "") -> str:
        return self.storage.save(content, content_type)

    def get_path(self, filename: str) -> Path | None:
        return self.storage.path(filename)
