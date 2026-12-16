from threading import Lock
from sqlalchemy import delete, select
from app.application.ports import PushSubscriptionRepository
from app.domain.entities import PushSubscription
from .models import PushSubscriptionRow


def _to_entity(row: PushSubscriptionRow) -> PushSubscription:
    return PushSubscription(
        id=row.id,
        user_id=row.user_id,
        endpoint=row.endpoint,
        p256dh=row.p256dh,
        auth=row.auth,
    )


class SQLPushSubscriptionRepository(PushSubscriptionRepository):
    def __init__(self, sessions):
        self.sessions = sessions

    def upsert(self, subscription: PushSubscription) -> PushSubscription:
        with self.sessions.begin() as session:
            existing = session.scalar(
                select(PushSubscriptionRow).where(
                    PushSubscriptionRow.endpoint == subscription.endpoint
                )
            )
            if existing is not None:
                existing.user_id = subscription.user_id
                existing.p256dh = subscription.p256dh
                existing.auth = subscription.auth
                return _to_entity(existing)
            session.add(
                PushSubscriptionRow(
                    id=subscription.id,
                    user_id=subscription.user_id,
                    endpoint=subscription.endpoint,
                    p256dh=subscription.p256dh,
                    auth=subscription.auth,
                )
            )
        return subscription

    def delete(self, user_id, endpoint: str) -> bool:
        with self.sessions.begin() as session:
            res = session.execute(
                delete(PushSubscriptionRow).where(
                    PushSubscriptionRow.user_id == user_id,
                    PushSubscriptionRow.endpoint == endpoint,
                )
            )
            return res.rowcount > 0

    def delete_by_endpoint(self, endpoint: str) -> None:
        with self.sessions.begin() as session:
            session.execute(
                delete(PushSubscriptionRow).where(
                    PushSubscriptionRow.endpoint == endpoint
                )
            )

    def list_for_user(self, user_id) -> list[PushSubscription]:
        with self.sessions() as session:
            rows = session.scalars(
                select(PushSubscriptionRow).where(PushSubscriptionRow.user_id == user_id)
            )
            return [_to_entity(r) for r in rows]


class InMemoryPushSubscriptionRepository(PushSubscriptionRepository):
    def __init__(self):
        self.items: dict[str, PushSubscription] = {}
        self.lock = Lock()

    def upsert(self, subscription: PushSubscription) -> PushSubscription:
        with self.lock:
            self.items[subscription.endpoint] = subscription
        return subscription

    def delete(self, user_id, endpoint: str) -> bool:
        with self.lock:
            existing = self.items.get(endpoint)
            if existing is None or existing.user_id != user_id:
                return False
            del self.items[endpoint]
            return True

    def delete_by_endpoint(self, endpoint: str) -> None:
        with self.lock:
            self.items.pop(endpoint, None)

    def list_for_user(self, user_id) -> list[PushSubscription]:
        with self.lock:
            return [s for s in self.items.values() if s.user_id == user_id]
