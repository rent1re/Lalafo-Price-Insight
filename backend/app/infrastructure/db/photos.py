from threading import Lock
from sqlalchemy import func, select, update
from app.application.dto import StoredPhoto
from app.application.ports import PhotoStorage, PhotoVectorStore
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

class SQLPhotoVectors(PhotoVectorStore):
    def __init__(self, sessions):
        self.sessions = sessions

    def set(self, photo_id, vector):
        with self.sessions.begin() as session:
            session.execute(
                update(PhotoRow).where(PhotoRow.id == photo_id).values(embedding=vector)
            )

    def all(self):
        with self.sessions() as session:
            rows = session.execute(
                select(PhotoRow.id, PhotoRow.embedding).where(PhotoRow.embedding.is_not(None))
            )
            return {photo_id: vector for photo_id, vector in rows}

    def without_vector(self, limit):
        with self.sessions() as session:
            stmt = (
                select(PhotoRow.id)
                .where(PhotoRow.embedding.is_(None))
                .order_by(PhotoRow.created_at)
                .limit(limit)
            )
            return list(session.scalars(stmt))


class InMemoryPhotoVectors(PhotoVectorStore):
    def __init__(self, photos: InMemoryPhotoStorage):
        self.photos = photos
        self.items: dict = {}

    def set(self, photo_id, vector):
        if photo_id in self.photos.items:
            self.items[photo_id] = vector

    def all(self):
        return dict(self.items)

    def without_vector(self, limit):
        return [i for i in list(self.photos.items) if i not in self.items][:limit]
