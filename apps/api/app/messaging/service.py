from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import and_, case, delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.community.access import share_community
import app.media.lifecycle  # noqa: F401 — register rollback cleanup for voice uploads
from app.media.account_cleanup import queue_media_deletions
from app.media.storage import MediaStorage
from app.media.voice import AUDIO_TYPE
from app.messaging.age_policy import eligible_ages
from app.models.identity import Account, AccountStatus
from app.models.message_request import MessageRequest
from app.models.private_message import PrivateMessage
from app.models.profile import UserProfile
from app.models.profile_avatar import ProfileAvatar
from app.models.request_notification import RequestNoticeKind, RequestNotification
from app.safety.policy import accounts_can_interact
from app.social.content import TargetKind, visible_content_author
from app.social.service import SocialRuleError


def _participant(account_id: UUID):
    return or_(MessageRequest.account_low == account_id, MessageRequest.account_high == account_id)


def _birth_date(account_id: UUID):
    return select(Account.birth_date).where(Account.id == account_id).correlate(None).scalar_subquery()


def needs_birth_date(db: Session, account_id: UUID) -> bool:
    return db.scalar(select(_birth_date(account_id))) is None


def _recipient_conditions(account_id: UUID):
    return (
        Account.status == AccountStatus.ACTIVE,
        accounts_can_interact(account_id, Account.id),
        share_community(account_id, Account.id),
        eligible_ages(_birth_date(account_id), Account.birth_date),
    )


def recipient_available(db: Session, account_id: UUID, other_id: UUID) -> bool:
    return account_id != other_id and db.scalar(
        select(Account.id).where(Account.id == other_id, *_recipient_conditions(account_id))
    ) is not None


def visible_requests(account_id: UUID):
    other = case(
        (MessageRequest.account_low == account_id, MessageRequest.account_high),
        else_=MessageRequest.account_low,
    )
    return (
        select(MessageRequest)
        .join(Account, Account.id == other)
        .where(
            _participant(account_id),
            *_recipient_conditions(account_id),
        )
    )


def request_contact(db: Session, *, sender_id: UUID, kind: TargetKind, content_id: UUID) -> None:
    other_id, _ = visible_content_author(db, viewer_id=sender_id, kind=kind, target_id=content_id)
    request_contact_with(db, sender_id=sender_id, other_id=other_id)


def request_contact_with(db: Session, *, sender_id: UUID, other_id: UUID) -> None:
    if not recipient_available(db, sender_id, other_id):
        raise SocialRuleError("Message request unavailable.")
    low, high = sorted((sender_id, other_id))
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    request_id = db.scalar(
        insert(MessageRequest)
        .values(account_low=low, account_high=high, sender_id=sender_id)
        .on_conflict_do_nothing(index_elements=["account_low", "account_high"])
        .returning(MessageRequest.id)
    )
    if request_id is not None:
        db.add(RequestNotification(
            recipient_id=other_id, kind=RequestNoticeKind.MESSAGE_REQUEST, message_request_id=request_id,
        ))


def message_request_between(db: Session, viewer_id: UUID, other_id: UUID) -> MessageRequest | None:
    low, high = sorted((viewer_id, other_id))
    return db.scalar(visible_requests(viewer_id).where(
        MessageRequest.account_low == low, MessageRequest.account_high == high,
    ))


def _request_details(account_id: UUID):
    return (
        visible_requests(account_id)
        .add_columns(UserProfile.visible_name, UserProfile.visible_username, Account.id, ProfileAvatar.id.is_not(None))
        .outerjoin(UserProfile, UserProfile.account_id == Account.id)
        .outerjoin(ProfileAvatar, and_(ProfileAvatar.account_id == Account.id, MessageRequest.accepted_at.is_not(None)))
    )


def conversation_details(db: Session, account_id: UUID, request_id: UUID):
    return db.execute(_request_details(account_id).where(
        MessageRequest.id == request_id, MessageRequest.accepted_at.is_not(None)
    )).one_or_none()


def list_requests(db: Session, *, account_id: UUID, after: UUID | None, limit: int, accepted: bool | None = None):
    query = _request_details(account_id).order_by(MessageRequest.id)
    if accepted is not None:
        query = query.where(MessageRequest.accepted_at.is_not(None) if accepted else MessageRequest.accepted_at.is_(None))
    if after is not None:
        query = query.where(MessageRequest.id > after)
    return list(db.execute(query.limit(limit)))


def accept_request(db: Session, *, account_id: UUID, request_id: UUID) -> bool:
    record = db.scalar(
        visible_requests(account_id)
        .where(MessageRequest.id == request_id, MessageRequest.sender_id != account_id)
        .with_for_update(of=MessageRequest)
    )
    if record is None:
        return False
    if record.accepted_at is None:
        record.accepted_at = datetime.now(UTC)
        db.add(RequestNotification(
            recipient_id=record.sender_id, kind=RequestNoticeKind.MESSAGE_ACCEPTED, message_request_id=record.id,
        ))
        db.flush()
    return True


def remove_request(db: Session, *, account_id: UUID, request_id: UUID) -> list[str]:
    request = db.scalar(select(MessageRequest.id).where(
        MessageRequest.id == request_id, _participant(account_id),
    ).with_for_update())
    if request is None:
        return []
    keys = list(db.scalars(select(PrivateMessage.audio_key).where(
        PrivateMessage.request_id == request, PrivateMessage.audio_key.is_not(None),
    )))
    queue_media_deletions(db, keys)
    db.execute(delete(MessageRequest).where(MessageRequest.id == request))
    return keys


def require_conversation(db: Session, *, account_id: UUID, request_id: UUID, lock: bool = False) -> None:
    query = visible_requests(account_id).where(
        MessageRequest.id == request_id, MessageRequest.accepted_at.is_not(None)
    )
    if lock:
        query = query.with_for_update(of=MessageRequest)
    if db.scalar(query) is None:
        raise SocialRuleError("Conversation not found.")


def list_messages(
    db: Session, *, account_id: UUID, request_id: UUID, cursor: UUID | None, limit: int, forward: bool = False,
) -> list[PrivateMessage]:
    require_conversation(db, account_id=account_id, request_id=request_id)
    query = select(PrivateMessage).where(PrivateMessage.request_id == request_id)
    if cursor is not None:
        anchor = db.scalar(query.where(PrivateMessage.id == cursor))
        if anchor is None:
            raise SocialRuleError("Conversation cursor not found.")
        if forward:
            earlier_or_later = PrivateMessage.created_at > anchor.created_at
            next_id = PrivateMessage.id > anchor.id
        else:
            earlier_or_later = PrivateMessage.created_at < anchor.created_at
            next_id = PrivateMessage.id < anchor.id
        query = query.where(or_(earlier_or_later, and_(PrivateMessage.created_at == anchor.created_at, next_id)))
    order = (PrivateMessage.created_at, PrivateMessage.id) if forward else (
        PrivateMessage.created_at.desc(), PrivateMessage.id.desc()
    )
    return list(db.scalars(query.order_by(*order).limit(limit)))


def lock_messaging_account(db: Session, account_id: UUID) -> bool:
    # Account deletion takes an exclusive account lock before cascading conversations.
    sender = db.scalar(select(Account.id).where(
        Account.id == account_id, Account.status == AccountStatus.ACTIVE,
    ).with_for_update(read=True, key_share=True))
    return sender is not None


def send_message(db: Session, *, account_id: UUID, request_id: UUID, body: str) -> PrivateMessage:
    require_conversation(db, account_id=account_id, request_id=request_id, lock=True)
    message = PrivateMessage(request_id=request_id, sender_id=account_id, body=body)
    db.add(message)
    db.flush()
    return message


def send_voice_message(
    db: Session, storage: MediaStorage, *, account_id: UUID, request_id: UUID, content: bytes, duration_ms: int,
) -> PrivateMessage:
    require_conversation(db, account_id=account_id, request_id=request_id, lock=True)
    key = f"{uuid4().hex}.m4a"
    storage.put(key, content, AUDIO_TYPE)
    db.info.setdefault("media_pending_uploads", []).append((storage, key))
    message = PrivateMessage(request_id=request_id, sender_id=account_id, body="", audio_key=key,
                             audio_size=len(content), audio_duration_ms=duration_ms)
    db.add(message)
    db.flush()
    return message


def visible_voice_message(db: Session, *, account_id: UUID, request_id: UUID, message_id: UUID) -> PrivateMessage:
    require_conversation(db, account_id=account_id, request_id=request_id)
    message = db.scalar(select(PrivateMessage).where(
        PrivateMessage.request_id == request_id, PrivateMessage.id == message_id,
        PrivateMessage.audio_key.is_not(None),
    ))
    if message is None:
        raise SocialRuleError("Voice message not found.")
    return message


def latest_seen_message(db: Session, request_id: UUID, sender_id: UUID) -> UUID | None:
    return db.scalar(select(PrivateMessage.id).where(
        PrivateMessage.request_id == request_id, PrivateMessage.sender_id == sender_id, PrivateMessage.read_at.is_not(None),
    ).order_by(PrivateMessage.created_at.desc(), PrivateMessage.id.desc()).limit(1))


def mark_messages_read(db: Session, *, account_id: UUID, request_id: UUID, message_ids: list[UUID]):
    require_conversation(db, account_id=account_id, request_id=request_id, lock=True)
    db.execute(update(PrivateMessage).where(
        PrivateMessage.request_id == request_id, PrivateMessage.sender_id != account_id,
        PrivateMessage.id.in_(message_ids), PrivateMessage.read_at.is_(None),
    ).values(read_at=datetime.now(UTC)))
