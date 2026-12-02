"""Social's interface for reporting and hiding content."""
import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.comment import Comment
from app.models.community import MembershipStatus, UnitMembership
from app.models.identity import Account, AccountStatus
from app.models.post import Post
from app.social.service import SocialRuleError, require_visible_post

TargetKind = Literal["post", "comment"]


def reportable_unit(
    db: Session, *, kind: TargetKind, target_id: uuid.UUID, viewer_id: uuid.UUID
) -> uuid.UUID:
    if kind == "post":
        return require_visible_post(db, post_id=target_id, viewer_id=viewer_id, lock=True).unit_id

    post_id = db.scalar(select(Comment.post_id).where(Comment.id == target_id))
    if post_id is None:
        raise SocialRuleError("Content not found.")
    post = require_visible_post(db, post_id=post_id, viewer_id=viewer_id, lock=True)
    comment = db.scalar(
        select(Comment)
        .join(Account, Account.id == Comment.author_account_id)
        .join(UnitMembership, UnitMembership.account_id == Comment.author_account_id)
        .where(
            Comment.id == target_id,
            Comment.hidden_at.is_(None),
            Account.status == AccountStatus.ACTIVE,
            UnitMembership.status == MembershipStatus.APPROVED,
            UnitMembership.unit_id == post.unit_id,
        )
        .with_for_update(of=Comment)
    )
    if comment is None:
        raise SocialRuleError("Content not found.")
    return post.unit_id


def review_bodies(
    db: Session, *, unit_id: uuid.UUID, targets: list[tuple[TargetKind, uuid.UUID]]
) -> dict[tuple[TargetKind, uuid.UUID], str]:
    bodies: dict[tuple[TargetKind, uuid.UUID], str] = {}
    post_ids = [target_id for kind, target_id in targets if kind == "post"]
    comment_ids = [target_id for kind, target_id in targets if kind == "comment"]
    if post_ids:
        posts = db.execute(select(Post.id, Post.body).where(Post.unit_id == unit_id, Post.id.in_(post_ids)))
        bodies.update({("post", target_id): body for target_id, body in posts})
    if comment_ids:
        comments = db.execute(
            select(Comment.id, Comment.body)
            .join(Post, Post.id == Comment.post_id)
            .where(Post.unit_id == unit_id, Comment.id.in_(comment_ids))
        )
        bodies.update({("comment", target_id): body for target_id, body in comments})
    return bodies


def hide_content(
    db: Session, *, unit_id: uuid.UUID, kind: TargetKind, target_id: uuid.UUID, hidden_at: datetime
) -> bool:
    if kind == "post":
        statement = update(Post).where(Post.id == target_id, Post.unit_id == unit_id)
        model = Post
    else:
        unit_posts = select(Post.id).where(Post.unit_id == unit_id)
        statement = update(Comment).where(Comment.id == target_id, Comment.post_id.in_(unit_posts))
        model = Comment
    # Preserve the first hide timestamp if several people reported the same target.
    result = db.execute(statement.values(hidden_at=func.coalesce(model.hidden_at, hidden_at)).returning(model.id))
    return result.scalar_one_or_none() is not None
