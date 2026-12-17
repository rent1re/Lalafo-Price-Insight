from threading import Lock
from sqlalchemy import func, select
from app.application.dto import StoredPhoto
from app.application.ports import PhotoStorage
from .models import PhotoRow


def _photo(row: PhotoRow) -> StoredPhoto:
    return StoredPhoto(row.id, row.owner_id, row.media_type, row.content)


class SQLPhotoStorage(PhotoStorage):
    """Photos as bytes in the database: Render's disk is wiped on every restart."""

    def __init__(self, sessions):
        self.sessions = sessions

    def add(self, photo):
        with self.sessions.begin() as session:
            session.add(
                PhotoRow(
                    id=photo.id,
                    owner_id=photo.owner_id,
                    media_type=photo.media_type,
                    content=photo.content,
                )
            )

    def get(self, id):
        with self.sessions() as session:
            row = session.get(PhotoRow, id)
            return _photo(row) if row else None

    def count(self, owner_id):
        with self.sessions() as session:
            stmt = select(func.count()).where(PhotoRow.owner_id == owner_id)
            return session.scalar(stmt.select_from(PhotoRow))

    def delete(self, id):
        with self.sessions.begin() as session:
            row = session.get(PhotoRow, id)
            if row is not None:
                session.delete(row)


class InMemoryPhotoStorage(PhotoStorage):
    def __init__(self):
        self.items: dict = {}
        self.lock = Lock()

    def add(self, photo):
        with self.lock:
            self.items[photo.id] = photo

    def get(self, id):
        return self.items.get(id)

    def count(self, owner_id):
        return sum(p.owner_id == owner_id for p in list(self.items.values()))

    def delete(self, id):
        with self.lock:
            self.items.pop(id, None)
