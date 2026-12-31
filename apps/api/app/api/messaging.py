from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from app.api.avatar_response import avatar_response
from app.api.dependencies.identity import get_current_session, get_passive_session, get_refreshable_session, require_csrf_without_touch
from app.api.media_responses import serve_recording
from app.core.database import db_session
from app.identity.sessions import touch_session
from app.media.account_cleanup import purge_after_media_deletion
from app.media.process import MediaProcessorUnavailable
from app.media.storage import MediaStorage, MediaStorageError, get_media_storage
from app.media.voice import AUDIO_TYPE, InvalidVoiceError, VoiceTooLargeError, normalize_voice
from app.messaging.service import (
    accept_request, conversation_details, latest_seen_message, list_messages, list_requests, lock_messaging_account, mark_messages_read, needs_birth_date,
    remove_request, request_contact, require_conversation, send_message, send_voice_message, visible_voice_message,
)
from app.models.identity import UserSession
from app.social.content import TargetKind
from app.social.service import SocialRuleError

router = APIRouter(prefix="/api/v1/messaging/requests", tags=["messaging"])


def _write_session(session: UserSession = Depends(require_csrf_without_touch), db: Session = db_session) -> UserSession:
    if not lock_messaging_account(db, session.account_id):
        raise HTTPException(401, "La sesión ya no está disponible.")
    touch_session(db, session)
    return session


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
    data: CreateRequest, session: UserSession = Depends(_write_session), db: Session = db_session,
) -> None:
    try:
        request_contact(db, sender_id=session.account_id, kind=data.kind, content_id=data.content_id)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Message request unavailable.") from None


@router.put("/{request_id}/accept", status_code=204)
def accept(
    request_id: UUID, session: UserSession = Depends(_write_session), db: Session = db_session,
) -> None:
    if not accept_request(db, account_id=session.account_id, request_id=request_id):
        raise HTTPException(status_code=404, detail="Request not found.")


@router.delete("/{request_id}", status_code=204)
def remove(
    request_id: UUID, session: UserSession = Depends(_write_session), db: Session = db_session,
    storage: MediaStorage = Depends(get_media_storage),
) -> None:
    keys = remove_request(db, account_id=session.account_id, request_id=request_id)
    if keys:
        purge_after_media_deletion(db, storage, keys)


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class MessageAudio(BaseModel):
    url: str
    duration_ms: int


class MessageItem(BaseModel):
    id: UUID
    body: str
    created_at: datetime
    is_mine: bool
    is_read: bool
    audio: MessageAudio | None = None


class MessagePage(BaseModel):
    items: list[MessageItem]
    next_before: UUID | None
    next_after: UUID | None
    seen_message_id: UUID | None


def _message_item(message, viewer_id: UUID) -> MessageItem:
    created = message.created_at
    audio = None
    if message.audio_duration_ms is not None:
        audio = MessageAudio(url=f"{router.prefix}/{message.request_id}/messages/{message.id}/audio",
                             duration_ms=message.audio_duration_ms)
    return MessageItem(
        audio=audio, id=message.id, body=message.body, is_mine=message.sender_id == viewer_id, is_read=message.read_at is not None,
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
    session: UserSession = Depends(_write_session), db: Session = db_session,
) -> MessageItem:
    try:
        message = send_message(db, account_id=session.account_id, request_id=request_id, body=data.body)
        db.commit()
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
    return _message_item(message, session.account_id)


@router.post("/{request_id}/messages/audio", response_model=MessageItem, status_code=201)
def create_voice_message(
    request_id: UUID, audio: Annotated[UploadFile, File()],
    session: UserSession = Depends(_write_session), db: Session = db_session,
    storage: MediaStorage = Depends(get_media_storage),
) -> MessageItem:
    try:
        require_conversation(db, account_id=session.account_id, request_id=request_id)
        content, duration_ms = normalize_voice(audio.file)
        message = send_voice_message(db, storage, account_id=session.account_id, request_id=request_id,
                                     content=content, duration_ms=duration_ms)
    except SocialRuleError:
        raise HTTPException(404, "Conversation not found.") from None
    except VoiceTooLargeError:
        raise HTTPException(413, "El audio supera el límite de 4 MB.") from None
    except InvalidVoiceError as exc:
        raise HTTPException(422, str(exc)) from None
    except (MediaProcessorUnavailable, MediaStorageError, OSError):
        raise HTTPException(503, "El audio no se pudo guardar. Intentá nuevamente.") from None
    return _message_item(message, session.account_id)


@router.get("/{request_id}/messages/{message_id}/audio")
@router.head("/{request_id}/messages/{message_id}/audio", include_in_schema=False)
def get_voice_message(
    request_id: UUID, message_id: UUID, request: Request,
    session: UserSession = Depends(get_passive_session), db: Session = db_session,
    storage: MediaStorage = Depends(get_media_storage),
) -> Response:
    try:
        message = visible_voice_message(db, account_id=session.account_id, request_id=request_id, message_id=message_id)
        return serve_recording(request, storage, key=message.audio_key, size=message.audio_size,
                               media_type=AUDIO_TYPE, filename=f"{message.id}.m4a")
    except SocialRuleError:
        raise HTTPException(404, "Audio no disponible.") from None
    except MediaStorageError:
        raise HTTPException(503, "El audio no se pudo cargar.") from None


class ReadMessages(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_ids: list[UUID] = Field(min_length=1, max_length=50)


@router.put("/{request_id}/messages/read", status_code=204)
def mark_read(
    request_id: UUID, data: ReadMessages,
    session: UserSession = Depends(_write_session), db: Session = db_session,
) -> None:
    try:
        mark_messages_read(db, account_id=session.account_id, request_id=request_id, message_ids=data.message_ids)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
