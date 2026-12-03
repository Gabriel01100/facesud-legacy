from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, get_passive_session, require_csrf
from app.core.database import get_db
from app.messaging.service import accept_request, list_messages, list_requests, remove_request, request_contact, send_message
from app.models.identity import UserSession
from app.social.content import TargetKind
from app.social.service import SocialRuleError

router = APIRouter(prefix="/api/v1/messaging/requests", tags=["messaging"])

# Pending approval of the age and safeguarding policy.
PRIVATE_CHAT_ENABLED = False


class CreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: TargetKind
    content_id: UUID


class RequestItem(BaseModel):
    id: UUID
    display_name: str | None
    username: str | None
    state: Literal["incoming", "outgoing", "accepted"]


class RequestPage(BaseModel):
    items: list[RequestItem]
    next_after: UUID | None
    chat_enabled: bool


@router.get("", response_model=RequestPage)
def get_requests(
    after: UUID | None = None, limit: int = Query(default=25, ge=1, le=50),
    session: UserSession = Depends(get_current_session), db: Session = Depends(get_db),
) -> RequestPage:
    rows = list_requests(db, account_id=session.account_id, after=after, limit=limit + 1)
    items = [
        RequestItem(
            id=record.id, display_name=name, username=username,
            state="accepted" if record.accepted_at else "outgoing" if record.sender_id == session.account_id else "incoming",
        )
        for record, name, username in rows[:limit]
    ]
    return RequestPage(
        items=items, next_after=items[-1].id if len(rows) > limit else None,
        chat_enabled=PRIVATE_CHAT_ENABLED,
    )


@router.post("", status_code=204)
def send_request(
    data: CreateRequest, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> None:
    try:
        request_contact(db, sender_id=session.account_id, kind=data.kind, content_id=data.content_id)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Content not found.") from None


@router.put("/{request_id}/accept", status_code=204)
def accept(
    request_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> None:
    if not accept_request(db, account_id=session.account_id, request_id=request_id):
        raise HTTPException(status_code=404, detail="Request not found.")


@router.delete("/{request_id}", status_code=204)
def remove(
    request_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> None:
    remove_request(db, account_id=session.account_id, request_id=request_id)


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class MessageItem(BaseModel):
    id: UUID
    body: str
    created_at: datetime
    is_mine: bool


class MessagePage(BaseModel):
    items: list[MessageItem]
    next_before: UUID | None


def _message_item(message, viewer_id: UUID) -> MessageItem:
    created = message.created_at
    return MessageItem(
        id=message.id, body=message.body, is_mine=message.sender_id == viewer_id,
        created_at=created if created.tzinfo is not None else created.replace(tzinfo=UTC),
    )


def _require_chat_enabled() -> None:
    if not PRIVATE_CHAT_ENABLED:
        raise HTTPException(status_code=403, detail="Private messages are disabled.")


@router.get("/{request_id}/messages", response_model=MessagePage)
def get_messages(
    request_id: UUID, before: UUID | None = None, limit: int = Query(default=30, ge=1, le=50),
    session: UserSession = Depends(get_passive_session), db: Session = Depends(get_db),
) -> MessagePage:
    _require_chat_enabled()
    try:
        rows = list_messages(db, account_id=session.account_id, request_id=request_id, before=before, limit=limit + 1)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
    items = [_message_item(message, session.account_id) for message in reversed(rows[:limit])]
    return MessagePage(items=items, next_before=items[0].id if len(rows) > limit else None)


@router.post("/{request_id}/messages", response_model=MessageItem, status_code=201)
def create_message(
    request_id: UUID, data: MessageCreate,
    session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> MessageItem:
    _require_chat_enabled()
    try:
        message = send_message(db, account_id=session.account_id, request_id=request_id, body=data.body)
        db.commit()
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
    return _message_item(message, session.account_id)
