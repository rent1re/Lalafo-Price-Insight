import re
from collections import defaultdict
from urllib.parse import urlsplit
from app.application.dto import SimilarListing
from app.application.ports import SimilarListings

STOP_TOKENS = {"gb", "tb", "гб", "тб", "esim", "sim", "dual", "lte", "5g", "pro", "ssd"}


def _tokens(text: str, ignore: str = "") -> set[str]:
    words = {
        w
        for w in re.findall(r"[a-zа-яё0-9]+", text.casefold())
        if len(w) >= 2 and w not in STOP_TOKENS
    }
    if ignore:
        words.discard(ignore.casefold())
    return words


def _host(url: str) -> str:
    return urlsplit(url).netloc.removeprefix("www.").casefold() if url else ""


class RowsSimilarListings(SimilarListings):
    """Similar listings from the market rows the estimator was built from.

    Prioritizes same condition, model/title overlap, price proximity, and site diversity
    so comparisons span available Bishkek stores rather than collapsing to one site.
    """

    def __init__(self, rows: list[dict]):
        self.pool = defaultdict(list)
        for row in rows:
            key = row["category"], row["brand"].casefold()
            item = SimilarListing(row["title"], int(row["price"]), row.get("source_url") or "")
            self.pool[key].append(
                (row["condition"], _tokens(row["title"], row["brand"]), _host(item.source_url), item)
            )

    def find(self, category, brand, condition, near, limit=5, title=""):
        pool = self.pool.get((category, brand.casefold()), [])
        if not pool or limit <= 0:
            return []
        query = _tokens(title, brand) if title else set()
        ordered = sorted(
            pool,
            key=lambda p: (
                p[0] != condition,
                -(len(query & p[1])) if query else 0,
                abs(p[3].price - near),
                p[3].price,
            ),
        )
        # First take one top candidate per distinct source host within each relevance tier,
        # preserving exact condition priority, then fill remaining slots by score.
        chosen: list[SimilarListing] = []
        chosen_ids: set[int] = set()
        seen_hosts: set[str] = set()
        for exact_cond in (True, False):
            for idx, (row_cond, _, host, item) in enumerate(ordered):
                if len(chosen) >= limit:
                    break
                if (row_cond == condition) != exact_cond:
                    continue
                if host and host not in seen_hosts:
                    seen_hosts.add(host)
                    chosen.append(item)
                    chosen_ids.add(idx)
        for idx, (_, _, _, item) in enumerate(ordered):
            if len(chosen) >= limit:
                break
            if idx not in chosen_ids:
                chosen.append(item)
        return chosen
