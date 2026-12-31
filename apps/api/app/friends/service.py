from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.community.access import share_community
from app.friends.policy import friendship_pair
from app.friends.presence import active_presence
from app.identity.sessions import SESSION_IDLE_TTL
from app.models.friendship import Friendship
from app.models.identity import Account, AccountStatus, UserSession
from app.models.profile import UserProfile
from app.models.request_notification import RequestNoticeKind, RequestNotification
from app.safety.policy import accounts_can_interact
from app.social.content import TargetKind, visible_content_author


class FriendshipRuleError(Exception):
    pass


def request_friendship(db: Session, *, requester: UUID, kind: TargetKind, content_id: UUID) -> None:
    other, _ = visible_content_author(db, viewer_id=requester, kind=kind, target_id=content_id)
    request_friendship_with(db, requester=requester, other=other)


def request_friendship_with(db: Session, *, requester: UUID, other: UUID) -> None:
    available = db.scalar(select(Account.id).where(
        Account.id == other, Account.status == AccountStatus.ACTIVE, accounts_can_interact(requester, Account.id),
    ))
    if other == requester or available is None:
        raise FriendshipRuleError("Esta solicitud de amistad no está disponible.")
    low, high = sorted((requester, other))
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    friendship_id = db.scalar(
        insert(Friendship)
        .values(account_low=low, account_high=high, requester_id=requester)
        .on_conflict_do_nothing(index_elements=["account_low", "account_high"])
        .returning(Friendship.id)
    )
    if friendship_id is not None:
        db.add(RequestNotification(
            recipient_id=other, kind=RequestNoticeKind.FRIEND_REQUEST, friendship_id=friendship_id,
        ))


def visible_connections(account_id: UUID):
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


def friendship_between(db: Session, viewer_id: UUID, other_id: UUID) -> Friendship | None:
    return db.scalar(visible_connections(viewer_id).where(friendship_pair(viewer_id, other_id)))


def list_connections(db: Session, account_id: UUID, after: UUID | None, limit: int):
    query = (
        visible_connections(account_id)
        .add_columns(UserProfile.visible_name, UserProfile.visible_username)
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


def list_connected_friends(db: Session, account_id: UUID, limit: int) -> list[tuple[UUID, str | None, str | None]]:
    now = datetime.now(UTC)
    rows = db.execute(
        visible_connections(account_id)
        .with_only_columns(Friendship.id, UserProfile.visible_name, UserProfile.visible_username, UserSession.id)
        .outerjoin(UserProfile, UserProfile.account_id == Account.id)
        .join(UserSession, UserSession.account_id == Account.id)
        .where(Friendship.accepted_at.is_not(None), UserSession.revoked_at.is_(None),
               UserSession.expires_at > now,
               func.coalesce(UserSession.last_seen_at, UserSession.created_at) > now - SESSION_IDLE_TTL)
        .order_by(UserProfile.visible_name, UserProfile.visible_username, Friendship.id)
        .execution_options(yield_per=100)
    )
    connected = {}
    for batch in rows.partitions():
        online = active_presence([session_id for _, _, _, session_id in batch])
        for friendship_id, name, username, session_id in batch:
            if session_id in online:
                connected[friendship_id] = (friendship_id, name, username)
                if len(connected) == limit:
                    return list(connected.values())
    return list(connected.values())


def accepted_friend_account(db: Session, *, viewer_id: UUID, friendship_id: UUID) -> UUID | None:
    return db.scalar(
        visible_connections(viewer_id)
        .with_only_columns(Account.id)
        .where(Friendship.id == friendship_id, Friendship.accepted_at.is_not(None))
    )


def accept_request(db: Session, *, account_id: UUID, friendship_id: UUID) -> bool:
    record = db.scalar(
        visible_connections(account_id)
        .where(Friendship.id == friendship_id, Friendship.requester_id != account_id)
        .with_for_update(of=Friendship)
    )
    if record is None:
        return False
    if record.accepted_at is None:
        record.accepted_at = datetime.now(UTC)
        db.add(RequestNotification(
            recipient_id=record.requester_id, kind=RequestNoticeKind.FRIEND_ACCEPTED, friendship_id=record.id,
        ))
        db.flush()
    return True


def remove_connection(db: Session, *, account_id: UUID, friendship_id: UUID) -> None:
    db.execute(
        delete(Friendship).where(
            Friendship.id == friendship_id,
            or_(Friendship.account_low == account_id, Friendship.account_high == account_id),
        )
    )
