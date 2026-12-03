from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.models.comment_notification import CommentNotification
from app.social.visibility import visible_comments_on_own_posts


def notify_post_author(db: Session, *, comment_id: UUID, author_id: UUID, recipient_id: UUID) -> None:
    if author_id != recipient_id:
        db.add(CommentNotification(recipient_id=recipient_id, comment_id=comment_id))


def _visible_notifications(recipient_id: UUID):
    comments = visible_comments_on_own_posts(recipient_id).subquery()
    return (
        select(CommentNotification, comments.c.post_id)
        .join(comments, comments.c.comment_id == CommentNotification.comment_id)
        .where(CommentNotification.recipient_id == recipient_id)
    )


def list_notifications(
    db: Session, *, recipient_id: UUID, limit: int, before: datetime | None, before_id: UUID | None
):
    query = _visible_notifications(recipient_id)
    if before is not None and before_id is not None:
        before = before.astimezone(UTC)
        query = query.where(
            or_(
                CommentNotification.created_at < before,
                and_(CommentNotification.created_at == before, CommentNotification.id < before_id),
            )
        )
    return list(db.execute(query.order_by(CommentNotification.created_at.desc(), CommentNotification.id.desc()).limit(limit)))


def mark_read(db: Session, *, recipient_id: UUID, notification_id: UUID) -> bool:
    visible = _visible_notifications(recipient_id).with_only_columns(CommentNotification.id)
    result = db.execute(
        update(CommentNotification)
        .where(CommentNotification.id == notification_id, CommentNotification.id.in_(visible))
        .values(read_at=func.coalesce(CommentNotification.read_at, func.now()))
        .returning(CommentNotification.id)
    )
    return result.scalar_one_or_none() is not None
