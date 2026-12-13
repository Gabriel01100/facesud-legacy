from sqlalchemy import and_, case, or_, select

from app.models.friendship import Friendship


def friendship_pair(account_id, other_id):
    return or_(
        and_(Friendship.account_low == account_id, Friendship.account_high == other_id),
        and_(Friendship.account_high == account_id, Friendship.account_low == other_id),
    )


def are_friends(account_id, other_id, *, as_of=None):
    conditions = [friendship_pair(account_id, other_id), Friendship.accepted_at.is_not(None)]
    if as_of is not None:
        conditions.append(Friendship.accepted_at <= as_of)
    return (
        select(Friendship.id)
        .where(*conditions)
        .correlate_except(Friendship)
        .exists()
    )


def accepted_friend_ids(account_id, *, as_of=None):
    other = case((Friendship.account_low == account_id, Friendship.account_high), else_=Friendship.account_low)
    query = select(other).where(
        or_(Friendship.account_low == account_id, Friendship.account_high == account_id),
        Friendship.accepted_at.is_not(None),
    )
    if as_of is not None:
        query = query.where(Friendship.accepted_at <= as_of)
    return query
