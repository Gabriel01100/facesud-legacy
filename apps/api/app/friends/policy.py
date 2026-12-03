from sqlalchemy import and_, or_, select

from app.models.friendship import Friendship


def friendship_pair(account_id, other_id):
    return or_(
        and_(Friendship.account_low == account_id, Friendship.account_high == other_id),
        and_(Friendship.account_high == account_id, Friendship.account_low == other_id),
    )


def are_friends(account_id, other_id):
    return (
        select(Friendship.id)
        .where(friendship_pair(account_id, other_id), Friendship.accepted_at.is_not(None))
        .correlate_except(Friendship)
        .exists()
    )
