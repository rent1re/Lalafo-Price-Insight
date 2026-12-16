import json
import logging
from pywebpush import WebPushException, webpush
from app.application.dto import NotificationType
from app.application.ports import Notifier, PushSubscriptionRepository
from app.domain.entities import PushSubscription

log = logging.getLogger("uvicorn.error")


class WebPushNotifier(Notifier):
    """Sends Web Push VAPID notifications and prunes 404/410 expired subscriptions."""

    def __init__(
        self,
        subscriptions: PushSubscriptionRepository,
        vapid_private_key: str,
        vapid_claims_sub: str,
    ):
        self.subscriptions = subscriptions
        self.vapid_private_key = vapid_private_key
        self.vapid_claims_sub = vapid_claims_sub

    def send(
        self,
        subscription: PushSubscription,
        event: NotificationType,
        title: str,
        body: str,
        url: str = "/",
    ) -> None:
        if not self.vapid_private_key:
            return
        payload = json.dumps(
            {"event": event.value, "title": title, "body": body, "url": url},
            ensure_ascii=False,
        )
        try:
            webpush(
                subscription_info={
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                },
                data=payload,
                vapid_private_key=self.vapid_private_key,
                vapid_claims={"sub": self.vapid_claims_sub},
            )
        except WebPushException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (404, 410):
                self.subscriptions.delete_by_endpoint(subscription.endpoint)
            else:
                log.warning("WebPush failed (%s) for %s", status, subscription.endpoint)
