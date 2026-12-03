import uuid
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.comment import Comment
from app.models.post import Post
from app.models.identity import Account
from app.social.service import SocialRuleError, require_visible_post
from app.social.visibility import visible_comment_conditions

TargetKind = Literal["post", "comment"]


def visible_content_author(
    db: Session, *, kind: TargetKind, target_id: uuid.UUID, viewer_id: uuid.UUID, lock: bool = True
) -> tuple[uuid.UUID, uuid.UUID | None]:
    if kind == "post":
        post = require_visible_post(db, post_id=target_id, viewer_id=viewer_id, lock=lock)
        return post.author_account_id, post.unit_id

    post_id = db.scalar(select(Comment.post_id).where(Comment.id == target_id))
    if post_id is None:
        raise SocialRuleError("Content not found.")
    post = require_visible_post(db, post_id=post_id, viewer_id=viewer_id, lock=lock)
    query = (
        select(Comment)
        .join(Account, Account.id == Comment.author_account_id)
        .join(Post, Post.id == Comment.post_id)
        .where(
            Comment.id == target_id,
            *visible_comment_conditions(viewer_id),
        )
    )
    if lock:
        query = query.with_for_update(of=Comment)
    comment = db.scalar(query)
    if comment is None:
        raise SocialRuleError("Content not found.")
    return comment.author_account_id, post.unit_id
