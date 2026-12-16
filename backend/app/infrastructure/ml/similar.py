from collections import defaultdict
from app.application.dto import SimilarListing
from app.application.ports import SimilarListings


class RowsSimilarListings(SimilarListings):
    """Similar listings from the market rows the estimator was built from.

    Same category and brand; listings in the same condition come first, then the rest,
    each group ordered by distance to the estimated price.
    """

    def __init__(self, rows: list[dict]):
        self.pool = defaultdict(list)
        for row in rows:
            key = row["category"], row["brand"].casefold()
            item = SimilarListing(row["title"], int(row["price"]), row.get("source_url") or "")
            self.pool[key].append((row["condition"], item))

    def find(self, category, brand, condition, near, limit=5):
        pool = self.pool.get((category, brand.casefold()), [])
        ordered = sorted(
            pool, key=lambda p: (p[0] != condition, abs(p[1].price - near), p[1].price)
        )
        return [item for _, item in ordered[:limit]]
