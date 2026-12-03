import uuid
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.comment import Comment
from app.models.community import MembershipStatus, UnitMembership
from app.models.identity import Account, AccountStatus
from app.safety.policy import accounts_can_interact
from app.social.service import SocialRuleError, require_visible_post

TargetKind = Literal["post", "comment"]


def visible_content_author(
    db: Session, *, kind: TargetKind, target_id: uuid.UUID, viewer_id: uuid.UUID
) -> tuple[uuid.UUID, uuid.UUID]:
    if kind == "post":
        post = require_visible_post(db, post_id=target_id, viewer_id=viewer_id, lock=True)
        return post.author_account_id, post.unit_id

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
            accounts_can_interact(viewer_id, Comment.author_account_id),
            Account.status == AccountStatus.ACTIVE,
            UnitMembership.status == MembershipStatus.APPROVED,
            UnitMembership.unit_id == post.unit_id,
        )
        .with_for_update(of=Comment)
    )
    if comment is None:
        raise SocialRuleError("Content not found.")
    return comment.author_account_id, post.unit_id
