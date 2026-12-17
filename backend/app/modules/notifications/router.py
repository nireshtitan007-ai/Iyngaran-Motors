from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.database import get_database
from app.core.dependencies import AuthenticatedUser, get_current_user
from app.core.exceptions import NotFoundError
from app.shared.bson_types import serialize_doc, to_object_id

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class NotificationOut(BaseModel):
    id: str
    business_id: str | None = None
    recipient_user_id: str
    type: str
    title: str
    body: str
    entity_type: str | None = None
    entity_id: str | None = None
    is_read: bool
    created_at: datetime


@router.get("", response_model=list[NotificationOut])
async def list_my_notifications(
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict]:
    db = get_database()
    cursor = db["notifications"].find(
        {"recipient_user_id": to_object_id(user.user_id)}
    ).sort("created_at", -1).limit(100)
    return [serialize_doc(d) for d in await cursor.to_list(length=100)]  # type: ignore[misc]


@router.patch("/{notification_id}/read", response_model=NotificationOut)
async def mark_notification_read(
    notification_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    db = get_database()
    updated = await db["notifications"].find_one_and_update(
        {
            "_id": to_object_id(notification_id),
            "recipient_user_id": to_object_id(user.user_id),
        },
        {"$set": {"is_read": True}},
        return_document=True,
    )
    if not updated:
        raise NotFoundError("Notification not found")
    return serialize_doc(updated)  # type: ignore[return-value]
