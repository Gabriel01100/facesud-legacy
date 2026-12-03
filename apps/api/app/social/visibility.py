from uuid import UUID

from sqlalchemy import select

from app.community.access import has_unit_access
from app.models.comment import Comment
from app.models.identity import Account, AccountStatus
from app.models.post import Post
from app.safety.policy import accounts_can_interact


def visible_comment_conditions(viewer_id: UUID):
    """Conditions for queries joining the comment author and the parent post."""
    return (
        Comment.hidden_at.is_(None),
        accounts_can_interact(viewer_id, Comment.author_account_id),
        Account.status == AccountStatus.ACTIVE,
        has_unit_access(Comment.author_account_id, Post.unit_id),
    )


def visible_comments_on_own_posts(viewer_id: UUID):
    return (
        select(Comment.id.label("comment_id"), Post.id.label("post_id"))
        .select_from(Comment)
        .join(Post, Post.id == Comment.post_id)
        .join(Account, Account.id == Comment.author_account_id)
        .where(
            Post.author_account_id == viewer_id,
            Post.hidden_at.is_(None),
            has_unit_access(viewer_id, Post.unit_id),
            *visible_comment_conditions(viewer_id),
        )
    )
