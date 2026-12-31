from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from app.api.avatar_response import avatar_response
from app.api.dependencies.identity import get_current_session, get_passive_session, get_refreshable_session, require_csrf
from app.core.database import db_session
from app.media.storage import MediaStorage, get_media_storage
from app.messaging.service import (
    accept_request, conversation_details, latest_seen_message, list_messages, list_requests, mark_messages_read, needs_birth_date,
    remove_request, request_contact, send_message,
)
from app.models.identity import UserSession
from app.social.content import TargetKind
from app.social.service import SocialRuleError

router = APIRouter(prefix="/api/v1/messaging/requests", tags=["messaging"])


class CreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: TargetKind
    content_id: UUID


class RequestItem(BaseModel):
    id: UUID
    display_name: str | None
    username: str | None
    state: Literal["incoming", "outgoing", "accepted"]
    avatar_url: str | None = None


def _avatar_url(request_id: UUID, has_avatar: bool) -> str | None:
    return f"/api/v1/messaging/requests/{request_id}/avatar" if has_avatar else None


class RequestPage(BaseModel):
    items: list[RequestItem]
    next_after: UUID | None
    needs_birth_date: bool


@router.get("", response_model=RequestPage)
def get_requests(
    after: UUID | None = None, section: Literal["conversations", "requests"] | None = None,
    limit: int = Query(default=25, ge=1, le=50),
    session: UserSession = Depends(get_refreshable_session), db: Session = db_session,
) -> RequestPage:
    rows = list_requests(
        db, account_id=session.account_id, after=after, limit=limit + 1,
        accepted=(section == "conversations") if section else None,
    )
    items = [
        RequestItem(
            id=record.id, display_name=name, username=username, avatar_url=_avatar_url(record.id, has_avatar),
            state="accepted" if record.accepted_at else "outgoing" if record.sender_id == session.account_id else "incoming",
        )
        for record, name, username, _, has_avatar in rows[:limit]
    ]
    return RequestPage(
        items=items, next_after=items[-1].id if len(rows) > limit else None,
        needs_birth_date=needs_birth_date(db, session.account_id),
    )


@router.get("/{request_id}", response_model=RequestItem)
def get_conversation(
    request_id: UUID, session: UserSession = Depends(get_current_session), db: Session = db_session,
) -> RequestItem:
    row = conversation_details(db, session.account_id, request_id)
    if row is None:
        raise HTTPException(404, "Conversation not found.")
    record, name, username, _, has_avatar = row
    return RequestItem(
        id=record.id, display_name=name, username=username, state="accepted",
        avatar_url=_avatar_url(record.id, has_avatar),
    )


@router.get("/{request_id}/avatar")
def get_conversation_avatar(
    request_id: UUID, session: UserSession = Depends(get_passive_session), db: Session = db_session,
    storage: MediaStorage = Depends(get_media_storage),
) -> Response:
    row = conversation_details(db, session.account_id, request_id)
    if row is None:
        raise HTTPException(404, "Conversation not found.")
    _, _, _, other_id, _ = row
    return avatar_response(db, storage, other_id)


@router.post("", status_code=204)
def send_request(
    data: CreateRequest, session: UserSession = Depends(require_csrf), db: Session = db_session,
) -> None:
    try:
        request_contact(db, sender_id=session.account_id, kind=data.kind, content_id=data.content_id)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Message request unavailable.") from None


@router.put("/{request_id}/accept", status_code=204)
def accept(
    request_id: UUID, session: UserSession = Depends(require_csrf), db: Session = db_session,
) -> None:
    if not accept_request(db, account_id=session.account_id, request_id=request_id):
        raise HTTPException(status_code=404, detail="Request not found.")


@router.delete("/{request_id}", status_code=204)
def remove(
    request_id: UUID, session: UserSession = Depends(require_csrf), db: Session = db_session,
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
    is_read: bool


class MessagePage(BaseModel):
    items: list[MessageItem]
    next_before: UUID | None
    next_after: UUID | None
    seen_message_id: UUID | None


def _message_item(message, viewer_id: UUID) -> MessageItem:
    created = message.created_at
    return MessageItem(
        id=message.id, body=message.body, is_mine=message.sender_id == viewer_id, is_read=message.read_at is not None,
        created_at=created if created.tzinfo is not None else created.replace(tzinfo=UTC),
    )


@router.get("/{request_id}/messages", response_model=MessagePage)
def get_messages(
    request_id: UUID, before: UUID | None = None, after: UUID | None = None,
    forward: bool = False, limit: int = Query(default=30, ge=1, le=50),
    session: UserSession = Depends(get_passive_session), db: Session = db_session,
) -> MessagePage:
    forward = forward or after is not None
    if before is not None and forward:
        raise HTTPException(status_code=422, detail="Choose a single message pagination direction.")
    try:
        rows = list_messages(
            db, account_id=session.account_id, request_id=request_id,
            cursor=after if forward else before, forward=forward, limit=limit + 1,
        )
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
    page = rows[:limit]
    if not forward:
        page.reverse()
    items = [_message_item(message, session.account_id) for message in page]
    return MessagePage(
        items=items,
        seen_message_id=latest_seen_message(db, request_id, session.account_id),
        next_before=items[0].id if not forward and len(rows) > limit else None,
        next_after=items[-1].id if forward and len(rows) > limit else None,
    )


@router.post("/{request_id}/messages", response_model=MessageItem, status_code=201)
def create_message(
    request_id: UUID, data: MessageCreate,
    session: UserSession = Depends(require_csrf), db: Session = db_session,
) -> MessageItem:
    try:
        message = send_message(db, account_id=session.account_id, request_id=request_id, body=data.body)
        db.commit()
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
    return _message_item(message, session.account_id)


class ReadMessages(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_ids: list[UUID] = Field(min_length=1, max_length=50)


@router.put("/{request_id}/messages/read", status_code=204)
def mark_read(
    request_id: UUID, data: ReadMessages,
    session: UserSession = Depends(require_csrf), db: Session = db_session,
) -> None:
    try:
        mark_messages_read(db, account_id=session.account_id, request_id=request_id, message_ids=data.message_ids)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
