from collections import defaultdict
from app.application.dto import SimilarListing
from app.application.ports import SimilarListings
from app.infrastructure.ml.models import ModelIndex, brand_key


class RowsSimilarListings(SimilarListings):
    """Similar listings from the market rows the estimator was built from.

    Same category and brand. Listings of the model the item names come first (same storage
    before other sizes), then the rest; within that, the same condition first, then the
    closest price.
    """

    def __init__(self, rows: list[dict]):
        self.index = ModelIndex(rows)
        self.pool = defaultdict(list)
        for row in rows:
            key = row["category"], brand_key(row["brand"])
            item = SimilarListing(row["title"], int(row["price"]), row.get("source_url") or "")
            model = (row.get("model") or "", row.get("storage_gb") or "")
            self.pool[key].append((model, row["condition"], item))

    def find(self, category, brand, condition, near, limit=5, title="", description="",
             same_model_only=False):
        pool = self.pool.get((category, brand_key(brand)), [])
        found = self.index.identify(category, brand, title, description) if title or description else None
        if same_model_only:
            if found is None:
                return []
            pool = [p for p in pool if p[0][0] == found[0]]

        def rank(p):
            (model, storage), cond, item = p
            same_model = found is not None and model == found[0]
            return (
                not same_model,
                not (same_model and storage == found[1]),
                cond != condition,
                abs(item.price - near),
                item.price,
            )

        return [item for *_, item in sorted(pool, key=rank)[:limit]]
