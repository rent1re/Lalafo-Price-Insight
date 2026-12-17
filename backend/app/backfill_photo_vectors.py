"""Index photos uploaded before photo search was on: python -m app.backfill_photo_vectors

Idempotent: only photos without a vector are processed. start.sh runs it in the background
when PHOTO_SEARCH_ENABLED=true, so a deploy needs no manual step (Render free has no shell).
"""

import sys
from app.application.use_cases.photo_vectors import BackfillPhotoVectors, IndexPhoto
from app.config import Settings
from app.infrastructure.db.photos import SQLPhotoStorage, SQLPhotoVectors
from app.infrastructure.db.session import open_database
from app.main import build_embedder


def main() -> int:
    settings = Settings.from_env()
    embedder = build_embedder(settings)
    if embedder is None or not settings.database_url:
        print("Photo search is off or DATABASE_URL is not set: nothing to index")
        return 0
    engine, sessions = open_database(settings.database_url)
    try:
        vectors = SQLPhotoVectors(sessions)
        index = IndexPhoto(SQLPhotoStorage(sessions), vectors, embedder)
        print("Photo vectors:", BackfillPhotoVectors(index, vectors).execute())
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
