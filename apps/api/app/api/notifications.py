from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.community import can_review
from app.api.dependencies.identity import get_passive_session, get_refreshable_session, require_csrf
from app.core.database import db_session
from app.models.admin import AdminAuditEvent
from app.models.identity import UserSession
from app.models.request_notification import RequestNoticeKind
from app.notifications.service import list_notifications, mark_read, workspace_activity

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


class NotificationItem(BaseModel):
    id: UUID
    kind: Literal["comment", "reaction", "community_post", "message"] | RequestNoticeKind
    post_id: UUID | None
    conversation_id: UUID | None
    unit_name: str | None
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
    session: UserSession = Depends(get_refreshable_session),
    db: Session = db_session,
) -> NotificationPage:
    if (before is None) != (before_id is None):
        raise HTTPException(status_code=422, detail="Both cursor values must be provided together.")
    rows = list_notifications(
        db, recipient_id=session.account_id, can_review_community=can_review(session, db),
        limit=limit + 1, before=before, before_id=before_id,
    )
    items = [
        NotificationItem(
            id=event.id,
            kind=event.kind,
            post_id=event.post_id,
            conversation_id=event.conversation_id,
            unit_name=event.unit_name,
            created_at=event.created_at.replace(tzinfo=UTC) if event.created_at.tzinfo is None else event.created_at,
            read=event.read_at is not None,
        )
        for event in rows[:limit]
    ]
    last = items[-1] if len(rows) > limit else None
    return NotificationPage(
        items=items,
        next_before=last.created_at if last else None,
        next_before_id=last.id if last else None,
    )


class WorkspaceActivity(BaseModel):
    unread_notifications: bool
    pending_friend_requests: bool
    unread_messages: bool


@router.get("/summary", response_model=WorkspaceActivity)
def get_workspace_activity(session: UserSession = Depends(get_passive_session), db: Session = db_session):
    return WorkspaceActivity.model_validate(workspace_activity(
        db, recipient_id=session.account_id, can_review_community=can_review(session, db),
    ))


@router.get("/warnings")
def warnings(session: UserSession = Depends(get_refreshable_session), db: Session = db_session):
    rows = db.execute(select(AdminAuditEvent.id, AdminAuditEvent.reason, AdminAuditEvent.created_at).where(
        AdminAuditEvent.resource == "account", AdminAuditEvent.action == "warn",
        AdminAuditEvent.resource_id == session.account_id,
    ).order_by(AdminAuditEvent.created_at.desc(), AdminAuditEvent.id.desc()).limit(25))
    return [{"id": id_, "message": message, "created_at": created_at} for id_, message, created_at in rows]


class NotificationReadBatch(BaseModel):
    notification_ids: list[UUID] = Field(min_length=1, max_length=50)


@router.put("/read", status_code=204)
def read_notifications(
    data: NotificationReadBatch, session: UserSession = Depends(require_csrf), db: Session = db_session,
) -> None:
    mark_read(
        db, recipient_id=session.account_id, notification_ids=data.notification_ids,
        can_review_community=can_review(session, db),
    )


@router.put("/{notification_id}/read", status_code=204)
def read_notification(
    notification_id: UUID, session: UserSession = Depends(require_csrf), db: Session = db_session
) -> None:
    if not mark_read(
        db, recipient_id=session.account_id, notification_ids=[notification_id], can_review_community=can_review(session, db),
    ):
        raise HTTPException(status_code=404, detail="Notification not found.")
