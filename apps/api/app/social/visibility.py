from typing import Literal
from uuid import UUID

from sqlalchemy import and_, or_, select

from app.community.access import has_active_membership, has_unit_access
from app.friends.policy import are_friends
from app.models.comment import Comment
from app.models.identity import Account, AccountStatus
from app.models.post import Post
from app.safety.policy import accounts_can_interact


PostAudience = Literal["community", "friends", "members"]


def original_personal_audience(account_id):
    return or_(Post.author_account_id == account_id, are_friends(account_id, Post.author_account_id))


def can_access_post_scope(account_id):
    return or_(
        and_(Post.unit_id.is_not(None), has_unit_access(account_id, Post.unit_id)),
        and_(
            Post.unit_id.is_(None),
            or_(
                Post.author_account_id == account_id,
                and_(or_(Post.members_since.is_(None), Post.created_at < Post.members_since),
                     are_friends(account_id, Post.author_account_id)),
                and_(Post.members_since.is_not(None), has_active_membership(account_id),
                     has_active_membership(Post.author_account_id)),
            ),
            accounts_can_interact(account_id, Post.author_account_id),
        ),
    )


def visible_interaction_history(viewer_id, actor_id, created_at):
    # Keep access to pre-discovery conversations within their original audience.
    return or_(Post.members_since.is_(None), created_at >= Post.members_since,
               actor_id == viewer_id, original_personal_audience(viewer_id))


def visible_comment_conditions(viewer_id: UUID):
    """Conditions for queries joining the comment author and the parent post."""
    return (
        Comment.hidden_at.is_(None),
        accounts_can_interact(viewer_id, Comment.author_account_id),
        Account.status == AccountStatus.ACTIVE,
        can_access_post_scope(Comment.author_account_id),
        visible_interaction_history(viewer_id, Comment.author_account_id, Comment.created_at),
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
            can_access_post_scope(viewer_id),
            *visible_comment_conditions(viewer_id),
        )
    )
