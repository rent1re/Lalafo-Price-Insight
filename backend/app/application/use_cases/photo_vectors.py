import logging
from ..ports import (
    EmbeddingFailed,
    ImageEmbedder,
    PhotoStorage,
    PhotoVectorStore,
)

log = logging.getLogger("uvicorn.error")


class IndexPhoto:
    """Computes and stores the vector of one photo. A failure is logged, never raised:
    the photo is already saved, and photo search simply will not find it."""

    def __init__(self, photos: PhotoStorage, vectors: PhotoVectorStore, embedder: ImageEmbedder):
        self.photos, self.vectors, self.embedder = photos, vectors, embedder

    def execute(self, photo_id, content: bytes | None = None) -> bool:
        if content is None:
            photo = self.photos.get(photo_id)
            if photo is None:
                return False
            content = photo.content
        try:
            self.vectors.set(photo_id, self.embedder.embed(content))
        except EmbeddingFailed as exc:
            log.warning("Photo %s not indexed for photo search: %s", photo_id, exc)
            return False
        return True


class BackfillPhotoVectors:
    """Indexes photos uploaded before photo search was switched on."""

    def __init__(self, index: IndexPhoto, vectors: PhotoVectorStore, batch: int = 50):
        self.index, self.vectors, self.batch = index, vectors, batch

    def execute(self) -> dict[str, int]:
        done = failed = 0
        tried: set = set()
        while True:
            ids = [i for i in self.vectors.without_vector(self.batch + len(tried)) if i not in tried]
            if not ids:
                return {"indexed": done, "failed": failed}
            for photo_id in ids[: self.batch]:
                tried.add(photo_id)
                if self.index.execute(photo_id):
                    done += 1
                else:
                    failed += 1
