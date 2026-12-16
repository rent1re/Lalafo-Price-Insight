from uuid import UUID
from app.application.dto import NotificationType, PriceLabel
from app.application.ports import (
    Notifier,
    PushSubscriptionRepository,
    UserRepository,
)
from app.domain.entities import Listing, NotificationPreferences, PushSubscription, User
from .auth import Unauthorized
from .list_listings import BATCH, ListListings


class ManageNotifications:
    def __init__(
        self,
        users: UserRepository,
        subscriptions: PushSubscriptionRepository,
        notifier: Notifier,
    ):
        self.users = users
        self.subscriptions = subscriptions
        self.notifier = notifier

    def subscribe(
        self, user_id: UUID, endpoint: str, p256dh: str, auth: str
    ) -> PushSubscription:
        sub = PushSubscription(
            user_id=user_id, endpoint=endpoint, p256dh=p256dh, auth=auth
        )
        return self.subscriptions.upsert(sub)

    def unsubscribe(self, user_id: UUID, endpoint: str) -> bool:
        return self.subscriptions.delete(user_id, endpoint)

    def update_preferences(
        self, user_id: UUID, preferences: NotificationPreferences
    ) -> User:
        updated = self.users.update_preferences(user_id, preferences)
        if updated is None:
            raise Unauthorized()
        return updated

    def notify_below_market(self, listing: Listing, market_price: int) -> None:
        for user in self.users.list_all():
            if user.id == listing.owner_id:
                continue
            if not user.preferences.notify_below_market:
                continue
            if (
                user.preferences.saved_category
                and user.preferences.saved_category != listing.category
            ):
                continue
            for sub in self.subscriptions.list_for_user(user.id):
                self.notifier.send(
                    sub,
                    NotificationType.BELOW_MARKET,
                    "Объявление дешевле рынка",
                    f"{listing.title}: {listing.price} сом (рынок ~{market_price} сом)",
                    f"/?category={listing.category}",
                )

    def notify_email_verified(self, user: User) -> None:
        if not user.preferences.notify_email_verified:
            return
        for sub in self.subscriptions.list_for_user(user.id):
            self.notifier.send(
                sub,
                NotificationType.EMAIL_VERIFIED,
                "Почта подтверждена",
                "Канал уведомлений Lalafo Price Insight активен.",
                "/",
            )

    def notify_overpriced_listings(self, list_uc: ListListings) -> int:
        sent = 0
        offset = 0
        while True:
            page = list_uc.execute(limit=BATCH, offset=offset)
            for view in page:
                if view.label != PriceLabel.OVERPRICED or view.listing.owner_id is None:
                    continue
                owner = self.users.get(view.listing.owner_id)
                if owner is None or not owner.preferences.notify_overpriced:
                    continue
                for sub in self.subscriptions.list_for_user(owner.id):
                    self.notifier.send(
                        sub,
                        NotificationType.OVERPRICED,
                        "Цена выше рынка",
                        f"Снизьте цену на «{view.listing.title}» (оценка ~{view.market_price} сом).",
                        "/",
                    )
                    sent += 1
            if len(page) < BATCH:
                break
            offset += BATCH
        return sent
