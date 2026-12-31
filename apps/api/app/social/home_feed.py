from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import case, func, select, text, tuple_
from sqlalchemy.orm import Session

from app.friends.policy import accepted_friend_ids
from app.models.comment import Comment
from app.models.post import Post
from app.models.profile import UserProfile
from app.models.reaction import Reaction
from app.social.service import visible_posts


def _affinity(viewer_id: UUID, as_of: datetime):
    start = as_of - timedelta(days=30)
    # Count distinct posts so a long comment thread can't dominate the feed.
    interacted = select(Reaction.post_id).where(
        Reaction.account_id == viewer_id, Reaction.created_at.between(start, as_of),
    ).union(
        select(Comment.post_id).where(
            Comment.author_account_id == viewer_id, Comment.hidden_at.is_(None),
            Comment.created_at.between(start, as_of),
        ),
    )
    return (
        visible_posts(viewer_id, personal_only=True)
        .with_only_columns(Post.author_account_id.label("author_id"), func.count().label("interactions"))
        .where(Post.id.in_(interacted), Post.author_account_id != viewer_id)
        .group_by(Post.author_account_id)
        .subquery()
    )


def list_home_feed(
    db: Session, *, viewer_id: UUID, limit: int, as_of: datetime,
    before: tuple[int, datetime, UUID] | None = None,
):
    affinity = _affinity(viewer_id, as_of)
    affinity_points = case(
        (affinity.c.interactions >= 3, 3),
        else_=func.coalesce(affinity.c.interactions, 0),
    )
    relationship_points = case(
        (Post.author_account_id == viewer_id, 5),
        (Post.author_account_id.in_(accepted_friend_ids(viewer_id, as_of=as_of)), 5),
        else_=0,
    )
    freshness_points = case(
        (Post.created_at >= as_of - timedelta(days=1), 7),
        (Post.created_at >= as_of - timedelta(days=7), 4),
        (Post.created_at >= as_of - timedelta(days=30), 2),
        else_=0,
    )
    score = (freshness_points + relationship_points + affinity_points).label("score")
    query = (
        visible_posts(viewer_id, personal_only=True)
        .add_columns(UserProfile, score)
        .outerjoin(UserProfile, UserProfile.account_id == Post.author_account_id)
        .outerjoin(affinity, affinity.c.author_id == Post.author_account_id)
        .where(Post.created_at <= as_of)
    )
    if before is not None:
        query = query.where(tuple_(score, Post.created_at, Post.id) < before)
    if db.get_bind().dialect.name == "postgresql":
        # PostgreSQL can spend longer compiling the personalized sort than executing it.
        db.execute(text("SET LOCAL jit = off"))
    return list(db.execute(query.order_by(score.desc(), Post.created_at.desc(), Post.id.desc()).limit(limit)))
