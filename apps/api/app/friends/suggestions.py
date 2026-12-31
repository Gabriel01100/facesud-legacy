from uuid import UUID

from sqlalchemy import func, literal, select, union_all

from app.community.access import related_member_ids
from app.friends.policy import accepted_friend_ids, friendship_pair
from app.models.friendship import Friendship
from app.models.identity import Account, AccountStatus
from app.safety.policy import accounts_can_interact


def existing_connection(viewer_id: UUID, other_id):
    return select(Friendship.id).where(friendship_pair(viewer_id, other_id)).correlate_except(Friendship).exists()


def suggestion_signals(viewer_id: UUID):
    """Rank second-degree friendships and approved community overlap in one query."""
    friends = select(Account.id).where(
        Account.id.in_(accepted_friend_ids(viewer_id)),
        Account.status == AccountStatus.ACTIVE,
        accounts_can_interact(viewer_id, Account.id),
    ).cte()
    friend_ids = select(friends.c.id)
    edges = union_all(
        select(Friendship.account_low.label("mutual_id"), Friendship.account_high.label("candidate_id"))
        .where(Friendship.accepted_at.is_not(None), Friendship.account_low.in_(friend_ids)),
        select(Friendship.account_high, Friendship.account_low)
        .where(Friendship.accepted_at.is_not(None), Friendship.account_high.in_(friend_ids)),
    ).subquery()

    community = related_member_ids(viewer_id).subquery()
    signals = union_all(
        select(edges.c.candidate_id.label("account_id"), literal(1).label("mutual"), literal(0).label("community"))
        .where(edges.c.candidate_id != viewer_id, accounts_can_interact(edges.c.mutual_id, edges.c.candidate_id)),
        select(community.c.account_id, literal(0), literal(1)).where(community.c.account_id != viewer_id),
    ).subquery()
    return select(
        signals.c.account_id,
        func.sum(signals.c.mutual).label("mutual_friends"),
        func.max(signals.c.community).label("related_community"),
    ).group_by(signals.c.account_id).subquery()
