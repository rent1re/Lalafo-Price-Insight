from fastapi import APIRouter, BackgroundTasks, HTTPException
from app.application.dto import NotificationPreferences
from ..dependencies import Cases, CurrentUser
from ..schemas import (
    NotificationPreferencesSchema,
    PushSubscribeInput,
    PushUnsubscribeInput,
)

router = APIRouter(prefix="/push")


@router.get("/vapid-key")
def vapid_key(cases: Cases) -> dict[str, str]:
    return {"public_key": cases.vapid_public_key}


@router.post("/subscriptions", status_code=201)
def subscribe(
    data: PushSubscribeInput, cases: Cases, user: CurrentUser
) -> dict[str, str]:
    sub = cases.notifications.subscribe(
        user.id, data.endpoint, data.keys.p256dh, data.keys.auth
    )
    return {"id": str(sub.id), "endpoint": sub.endpoint}


@router.delete("/subscriptions", status_code=204)
def unsubscribe(
    data: PushUnsubscribeInput, cases: Cases, user: CurrentUser
) -> None:
    if not cases.notifications.unsubscribe(user.id, data.endpoint):
        raise HTTPException(404, "Подписка не найдена")


@router.get("/preferences")
def get_preferences(user: CurrentUser) -> NotificationPreferencesSchema:
    p = user.preferences
    return NotificationPreferencesSchema(
        notify_below_market=p.notify_below_market,
        notify_overpriced=p.notify_overpriced,
        notify_email_verified=p.notify_email_verified,
        saved_category=p.saved_category,
    )


@router.put("/preferences")
def update_preferences(
    data: NotificationPreferencesSchema, cases: Cases, user: CurrentUser
) -> NotificationPreferencesSchema:
    updated = cases.notifications.update_preferences(
        user.id,
        NotificationPreferences(
            notify_below_market=data.notify_below_market,
            notify_overpriced=data.notify_overpriced,
            notify_email_verified=data.notify_email_verified,
            saved_category=data.saved_category,
        ),
    )
    p = updated.preferences
    return NotificationPreferencesSchema(
        notify_below_market=p.notify_below_market,
        notify_overpriced=p.notify_overpriced,
        notify_email_verified=p.notify_email_verified,
        saved_category=p.saved_category,
    )


@router.post("/check-overpriced", status_code=202)
def check_overpriced(
    cases: Cases, user: CurrentUser, background: BackgroundTasks
) -> dict[str, str]:
    background.add_task(cases.notifications.notify_overpriced_listings, cases.listings)
    return {"status": "scheduled"}
