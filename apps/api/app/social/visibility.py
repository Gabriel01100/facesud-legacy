from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import aliased

from app.models.comment import Comment
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import Account, AccountStatus
from app.models.post import Post
from app.safety.policy import accounts_can_interact


def visible_comment_conditions(viewer_id: UUID):
    """Conditions for queries joining the comment author's account and membership."""
    return (
        Comment.hidden_at.is_(None),
        accounts_can_interact(viewer_id, Comment.author_account_id),
        Account.status == AccountStatus.ACTIVE,
        UnitMembership.status == MembershipStatus.APPROVED,
    )


def visible_comments_on_own_posts(viewer_id: UUID):
    viewer_membership = aliased(UnitMembership)
    return (
        select(Comment.id.label("comment_id"), Post.id.label("post_id"))
        .select_from(Comment)
        .join(Post, Post.id == Comment.post_id)
        .join(OrganizationUnit, OrganizationUnit.id == Post.unit_id)
        .join(Account, Account.id == Comment.author_account_id)
        .join(UnitMembership, UnitMembership.account_id == Comment.author_account_id)
        .join(
            viewer_membership,
            and_(
                viewer_membership.account_id == viewer_id,
                viewer_membership.unit_id == Post.unit_id,
                viewer_membership.status == MembershipStatus.APPROVED,
            ),
        )
        .where(
            Post.author_account_id == viewer_id,
            Post.hidden_at.is_(None),
            OrganizationUnit.status == UnitStatus.ACTIVE,
            UnitMembership.unit_id == Post.unit_id,
            *visible_comment_conditions(viewer_id),
        )
    )
