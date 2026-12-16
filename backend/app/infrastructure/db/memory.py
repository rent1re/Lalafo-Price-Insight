from threading import Lock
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

    def list(self, category, q, limit, offset):
        with self.lock:
            rows = list(reversed(self.items.values()))
        return [
            x
            for x in rows
            if (not category or x.category == category)
            and any(q.lower() in s.lower() for s in (x.title, x.brand, x.description))
        ][offset : offset + limit]
