from dataclasses import replace
from threading import Lock
from app.application.ports import ListingRepository, UserRepository
from app.domain.value_objects import ListingSource


class InMemoryListingRepository(ListingRepository):
    def __init__(self, users: UserRepository | None = None):
        self.items = {}
        self.users = users
        self.lock = Lock()

    def _enrich(self, listing):
        if self.users is None or listing.owner_id is None or listing.source != ListingSource.USER:
            return listing
        owner = self.users.get(listing.owner_id)
        if owner is None:
            return listing
        return replace(listing, owner_avatar_url=owner.avatar_url)

    def add(self, listing):
        with self.lock:
            self.items[listing.id] = listing
        return listing

    def get(self, id):
        with self.lock:
            item = self.items.get(id)
        return self._enrich(item) if item else None

    def delete(self, id):
        with self.lock:
            return self.items.pop(id, None) is not None

    def list(self, category, q, limit, offset):
        with self.lock:
            rows = list(reversed(self.items.values()))
        filtered = [
            self._enrich(x)
            for x in rows
            if (not category or x.category == category)
            and any(q.lower() in s.lower() for s in (x.title, x.brand, x.description))
        ]
        return filtered[offset : offset + limit]
