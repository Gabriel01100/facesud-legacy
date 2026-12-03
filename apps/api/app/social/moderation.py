"""Social's interface for reporting and hiding content."""
import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.comment import Comment
from app.models.post import Post
from app.social.content import TargetKind


def review_bodies(
    db: Session, *, unit_id: uuid.UUID | None, targets: list[tuple[TargetKind, uuid.UUID]]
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
    db: Session, *, unit_id: uuid.UUID | None, kind: TargetKind, target_id: uuid.UUID, hidden_at: datetime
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
