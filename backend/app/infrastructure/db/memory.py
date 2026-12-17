from threading import Lock
from app.application.dto import FeedFilter, FeedSort
from app.application.ports import ListingRepository


class InMemoryListingRepository(ListingRepository):
    def __init__(self):
        self.items = {}
        self.lock = Lock()

    def add(self, listing):
        with self.lock:
            self.items[listing.id] = listing
        return listing

    def get(self, id):
        with self.lock:
            return self.items.get(id)

    def delete(self, id):
        with self.lock:
            return self.items.pop(id, None) is not None

    def with_photos(self, photo_urls):
        wanted = set(photo_urls)
        with self.lock:
            return [x for x in self.items.values() if x.photo_url in wanted]

    def count_by_owner(self, owner_id):
        with self.lock:
            return sum(x.owner_id == owner_id for x in self.items.values())

    def list(self, category, q, limit, offset, owner_id=None, feed=None):
        feed = feed or FeedFilter()
        with self.lock:
            rows = list(reversed(self.items.values()))  # newest first
        if feed.sort != FeedSort.NEW:
            rows.sort(key=lambda x: x.price, reverse=feed.sort == FeedSort.EXPENSIVE)
        return [
            x
            for x in rows
            if (not category or x.category == category)
            and (owner_id is None or x.owner_id == owner_id)
            and (feed.condition is None or x.condition == feed.condition)
            and (feed.price_min is None or x.price >= feed.price_min)
            and (feed.price_max is None or x.price <= feed.price_max)
            and any(q.lower() in s.lower() for s in (x.title, x.brand, x.description))
        ][offset : offset + limit]
