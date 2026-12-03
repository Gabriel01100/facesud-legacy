from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.community.access import share_community
from app.models.friendship import Friendship
from app.models.identity import Account, AccountStatus
from app.models.profile import UserProfile
from app.safety.policy import accounts_can_interact
from app.social.content import TargetKind, visible_content_author


class FriendshipRuleError(Exception):
    pass


def request_friendship(db: Session, *, requester: UUID, kind: TargetKind, content_id: UUID) -> None:
    other, _ = visible_content_author(db, viewer_id=requester, kind=kind, target_id=content_id)
    if other == requester:
        raise FriendshipRuleError("You cannot send a friendship request to yourself.")
    low, high = sorted((requester, other))
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    db.execute(
        insert(Friendship)
        .values(account_low=low, account_high=high, requester_id=requester)
        .on_conflict_do_nothing(index_elements=["account_low", "account_high"])
    )


def _visible_connections(account_id: UUID):
    other = case((Friendship.account_low == account_id, Friendship.account_high), else_=Friendship.account_low)
    return (
        select(Friendship)
        .join(Account, Account.id == other)
        .where(
            or_(Friendship.account_low == account_id, Friendship.account_high == account_id),
            Account.status == AccountStatus.ACTIVE,
            accounts_can_interact(account_id, Account.id),
        )
    )


def list_connections(db: Session, account_id: UUID, after: UUID | None, limit: int):
    query = (
        _visible_connections(account_id)
        .add_columns(UserProfile.display_name, UserProfile.username)
        .outerjoin(
            UserProfile,
            (UserProfile.account_id == Account.id)
            & or_(Friendship.accepted_at.is_not(None), share_community(account_id, Account.id)),
        )
        .order_by(Friendship.id)
    )
    if after is not None:
        query = query.where(Friendship.id > after)
    return list(db.execute(query.limit(limit)))


def accepted_friend_account(db: Session, *, viewer_id: UUID, friendship_id: UUID) -> UUID | None:
    return db.scalar(
        _visible_connections(viewer_id)
        .with_only_columns(Account.id)
        .where(Friendship.id == friendship_id, Friendship.accepted_at.is_not(None))
    )


def accept_request(db: Session, *, account_id: UUID, friendship_id: UUID) -> bool:
    record = db.scalar(
        _visible_connections(account_id)
        .where(Friendship.id == friendship_id, Friendship.requester_id != account_id)
        .with_for_update(of=Friendship)
    )
    if record is None:
        return False
    if record.accepted_at is None:
        record.accepted_at = datetime.now(UTC)
        db.flush()
    return True


def remove_connection(db: Session, *, account_id: UUID, friendship_id: UUID) -> None:
    db.execute(
        delete(Friendship).where(
            Friendship.id == friendship_id,
            or_(Friendship.account_low == account_id, Friendship.account_high == account_id),
        )
    )
