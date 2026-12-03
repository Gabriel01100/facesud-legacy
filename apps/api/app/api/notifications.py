from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, require_csrf
from app.core.database import get_db
from app.models.identity import UserSession
from app.notifications.service import list_notifications, mark_read

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


class NotificationItem(BaseModel):
    id: UUID
    post_id: UUID
    created_at: datetime
    read: bool


class NotificationPage(BaseModel):
    items: list[NotificationItem]
    next_before: datetime | None
    next_before_id: UUID | None


@router.get("", response_model=NotificationPage)
def get_notifications(
    limit: int = Query(default=25, ge=1, le=50),
    before: AwareDatetime | None = None,
    before_id: UUID | None = None,
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> NotificationPage:
    if (before is None) != (before_id is None):
        raise HTTPException(status_code=422, detail="Both cursor values must be provided together.")
    rows = list_notifications(db, recipient_id=session.account_id, limit=limit + 1, before=before, before_id=before_id)
    items = [
        NotificationItem(
            id=event.id,
            post_id=post_id,
            created_at=event.created_at.replace(tzinfo=UTC) if event.created_at.tzinfo is None else event.created_at,
            read=event.read_at is not None,
        )
        for event, post_id in rows[:limit]
    ]
    last = items[-1] if len(rows) > limit else None
    return NotificationPage(
        items=items,
        next_before=last.created_at if last else None,
        next_before_id=last.id if last else None,
    )


@router.put("/{notification_id}/read", status_code=204)
def read_notification(
    notification_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)
) -> None:
    if not mark_read(db, recipient_id=session.account_id, notification_id=notification_id):
        raise HTTPException(status_code=404, detail="Notification not found.")
