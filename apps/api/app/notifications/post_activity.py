from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import DateTime, Uuid, func, insert, literal, select
from sqlalchemy.orm import Session

from app.community.access import has_unit_access
from app.models.community import CommunityPostPreference
from app.models.identity import Account, AccountStatus
from app.models.post import Post
from app.models.post_notification import PostNotification
from app.safety.policy import accounts_can_interact


def notify_reaction(db: Session, *, post: Post, reaction_id: UUID, actor_id: UUID) -> None:
    if post.author_account_id != actor_id:
        db.add(PostNotification(recipient_id=post.author_account_id, post_id=post.id, reaction_id=reaction_id))


def notify_community_post(db: Session, post: Post) -> None:
    if post.unit_id is None:
        return

    # One insert for the opted-in audience, without iterating over members in Python.
    new_id = func.lower(func.hex(func.randomblob(16))) if db.get_bind().dialect.name == "sqlite" else func.gen_random_uuid()
    recipients = (
        select(new_id, CommunityPostPreference.account_id, literal(post.id, Uuid),
               literal(datetime.now(UTC), DateTime(timezone=True)))
        .join(Account, Account.id == CommunityPostPreference.account_id)
        .where(
            CommunityPostPreference.unit_id == post.unit_id,
            CommunityPostPreference.account_id != post.author_account_id,
            Account.status == AccountStatus.ACTIVE,
            has_unit_access(CommunityPostPreference.account_id, post.unit_id),
            accounts_can_interact(post.author_account_id, CommunityPostPreference.account_id),
        )
    )
    db.execute(insert(PostNotification).from_select(["id", "recipient_id", "post_id", "created_at"], recipients))
