from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.community.access import share_community
from app.models.identity import Account, AccountStatus
from app.models.message_request import MessageRequest
from app.models.profile import UserProfile
from app.safety.policy import accounts_can_interact
from app.social.content import TargetKind, visible_content_author
from app.social.service import SocialRuleError


def _participant(account_id: UUID):
    return or_(MessageRequest.account_low == account_id, MessageRequest.account_high == account_id)


def _visible_requests(account_id: UUID):
    other = case(
        (MessageRequest.account_low == account_id, MessageRequest.account_high),
        else_=MessageRequest.account_low,
    )
    return (
        select(MessageRequest)
        .join(Account, Account.id == other)
        .where(
            _participant(account_id),
            Account.status == AccountStatus.ACTIVE,
            accounts_can_interact(account_id, Account.id),
            share_community(account_id, Account.id),
        )
    )


def request_contact(db: Session, *, sender_id: UUID, kind: TargetKind, content_id: UUID) -> None:
    other_id, _ = visible_content_author(db, viewer_id=sender_id, kind=kind, target_id=content_id)
    if other_id == sender_id:
        raise SocialRuleError("Content not found.")
    low, high = sorted((sender_id, other_id))
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    db.execute(insert(MessageRequest).values(
        account_low=low, account_high=high, sender_id=sender_id,
    ).on_conflict_do_nothing(index_elements=["account_low", "account_high"]))


def list_requests(db: Session, *, account_id: UUID, after: UUID | None, limit: int):
    query = (
        _visible_requests(account_id)
        .add_columns(UserProfile.display_name, UserProfile.username)
        .outerjoin(UserProfile, UserProfile.account_id == Account.id)
        .order_by(MessageRequest.id)
    )
    if after is not None:
        query = query.where(MessageRequest.id > after)
    return list(db.execute(query.limit(limit)))


def accept_request(db: Session, *, account_id: UUID, request_id: UUID) -> bool:
    record = db.scalar(
        _visible_requests(account_id)
        .where(MessageRequest.id == request_id, MessageRequest.sender_id != account_id)
        .with_for_update(of=MessageRequest)
    )
    if record is None:
        return False
    if record.accepted_at is None:
        record.accepted_at = datetime.now(UTC)
        db.flush()
    return True


def remove_request(db: Session, *, account_id: UUID, request_id: UUID) -> None:
    db.execute(delete(MessageRequest).where(MessageRequest.id == request_id, _participant(account_id)))
