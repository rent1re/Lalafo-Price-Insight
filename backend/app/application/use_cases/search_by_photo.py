from app.application.dto import ListingView
from ..ports import (
    EmbeddingFailed,
    ImageEmbedder,
    InvalidPhoto,
    ListingRepository,
    LoginAttempts,
    PhotoVectorStore,
    UserRepository,
)
from .estimate_price import EstimatePrice
from .sellers import with_sellers
from .upload_photo import MEDIA_TYPES, detect_extension

MAX_QUERY_BYTES = 5_000_000  # a phone photo; it is shrunk before the model sees it
TOP = 12
SEARCHES_PER_MINUTE = 10


class TooManySearches(Exception):
    retry_after = 60


class SearchByPhoto:
    """«Похоже на ваше фото»: published listings whose photos are closest to the query photo.

    The query photo is never stored. Throttled per client because every search runs the model.
    """

    def __init__(
        self,
        embedder: ImageEmbedder,
        vectors: PhotoVectorStore,
        repo: ListingRepository,
        pricing: EstimatePrice,
        users: UserRepository,
        attempts: LoginAttempts,
    ):
        self.embedder, self.vectors, self.repo = embedder, vectors, repo
        self.pricing, self.users, self.attempts = pricing, users, attempts

    def execute(
        self, content: bytes, client: str, top: int = TOP
    ) -> list[tuple[ListingView, float]]:
        if not content:
            raise InvalidPhoto("Пустой файл")
        if len(content) > MAX_QUERY_BYTES:
            raise InvalidPhoto("Фото больше 5 МБ, выберите другое")
        detect_extension(content)  # JPEG, PNG or WebP only
        key = "photo-search:" + client
        if self.attempts.blocked(key):
            raise TooManySearches()
        self.attempts.failed(key)  # every search counts, successful or not
        try:
            query = self.embedder.embed(content)
        except EmbeddingFailed:
            raise InvalidPhoto("Не удалось прочитать фото, попробуйте другое") from None
        ranked = self.embedder.nearest(query, self.vectors.all(), top * 3)
        urls = {
            f"/api/photos/{photo_id}.{ext}": score
            for photo_id, score in ranked
            for ext in MEDIA_TYPES
        }
        found = sorted(
            self.repo.with_photos(list(urls)), key=lambda x: -urls[x.photo_url]
        )[:top]
        views = with_sellers([self.pricing.view(x) for x in found], self.users)
        return [(v, round(urls[v.listing.photo_url], 3)) for v in views]
