import uuid
from datetime import UTC, datetime

from sqlalchemy import String, and_, case, cast, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.community.access import has_unit_access
from app.community.sectors import sector_in_unit
from app.friends.policy import accepted_friend_ids
from app.models.comment import Comment
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import Account, AccountStatus
from app.models.media import MediaAsset
from app.models.post import Post
from app.models.profile import UserProfile
from app.models.reaction import Reaction
from app.notifications.post_activity import notify_community_post, notify_reaction
from app.safety.policy import accounts_can_interact, blocked_account_ids
from app.social.visibility import (
    PostAudience, can_access_post_scope, original_personal_audience, personal_post_audience,
    visible_comment_conditions, visible_interaction_history,
)


class SocialRuleError(Exception):
    pass


def _approved_membership(db: Session, account_id: uuid.UUID) -> UnitMembership:
    membership = db.scalar(
        select(UnitMembership)
        .join(OrganizationUnit, OrganizationUnit.id == UnitMembership.unit_id)
        .where(
            UnitMembership.account_id == account_id,
            UnitMembership.status == MembershipStatus.APPROVED,
            OrganizationUnit.status == UnitStatus.ACTIVE,
        )
        .order_by(UnitMembership.requested_at, UnitMembership.id)
        .limit(1)
        .with_for_update()
    )
    if membership is None:
        raise SocialRuleError("Necesitás una vinculación comunitaria aprobada.")
    return membership


def _active_direct_unit(db: Session, account_id: uuid.UUID) -> uuid.UUID:
    unit_id = db.scalar(
        select(UnitMembership.unit_id)
        .join(OrganizationUnit, OrganizationUnit.id == UnitMembership.unit_id)
        .join(Account, Account.id == UnitMembership.account_id)
        .where(
            UnitMembership.account_id == account_id,
            UnitMembership.status == MembershipStatus.APPROVED,
            OrganizationUnit.status == UnitStatus.ACTIVE,
            Account.status == AccountStatus.ACTIVE,
        )
        .order_by(UnitMembership.requested_at, UnitMembership.id)
        .limit(1)
    )
    if unit_id is None:
        raise SocialRuleError("Necesitás una vinculación comunitaria aprobada.")
    return unit_id


def visible_posts(viewer_id: uuid.UUID, *, personal_only: bool = False):
    query = (
        select(Post)
        .join(Account, Account.id == Post.author_account_id)
        .where(
            Post.hidden_at.is_(None),
            Account.status == AccountStatus.ACTIVE,
        )
    )
    if personal_only:
        friend = Post.author_account_id.in_(accepted_friend_ids(viewer_id))
        return query.where(
            Post.unit_id.is_(None),
            personal_post_audience(viewer_id, friend=friend),
            Post.author_account_id.not_in(blocked_account_ids(viewer_id)),
        )
    return query.where(
        can_access_post_scope(viewer_id),
        or_(Post.unit_id.is_(None), has_unit_access(Post.author_account_id, Post.unit_id)),
        accounts_can_interact(viewer_id, Post.author_account_id),
    )


def visible_post_ids(db: Session, *, viewer_id: uuid.UUID, post_ids: list[uuid.UUID], friends_only: bool):
    query = visible_posts(viewer_id).with_only_columns(Post.id).where(Post.id.in_(post_ids))
    if friends_only:
        query = query.where(Post.unit_id.is_(None), original_personal_audience(viewer_id))
    return list(db.scalars(query))


def require_visible_post(
    db: Session, *, post_id: uuid.UUID, viewer_id: uuid.UUID, lock: bool = False
) -> Post:
    query = visible_posts(viewer_id)
    if db.scalar(select(Account.status).where(Account.id == viewer_id)) != AccountStatus.ACTIVE:
        raise SocialRuleError("An active account is required.")
    query = query.where(Post.id == post_id)
    if lock:
        query = query.with_for_update(of=Post)
    post = db.scalar(query)
    if post is None:
        _active_direct_unit(db, viewer_id)
        raise SocialRuleError("Post not found.")
    return post


def create_post(
    db: Session, *, author_id: uuid.UUID, body: str, unit_id: uuid.UUID | None = None, audience: PostAudience = "community",
    scripture_id: int | None = None, sector_id: uuid.UUID | None = None, image_only: bool = False,
) -> tuple[Post, UserProfile | None]:
    account = db.scalar(select(Account).where(Account.id == author_id).with_for_update(key_share=True))
    if account is not None and account.posting_restricted:
        raise SocialRuleError("Tu cuenta tiene restringida la publicación de contenido.")
    if account is None or account.status != AccountStatus.ACTIVE:
        raise SocialRuleError("An active account is required.")
    target_unit = None
    if audience == "community":
        membership = _approved_membership(db, author_id)
        target_unit = unit_id or membership.unit_id
        if unit_id is not None and not db.scalar(select(has_unit_access(author_id, target_unit))):
            raise SocialRuleError("This community is unavailable.")
    if sector_id is not None and (target_unit is None or db.scalar(sector_in_unit(sector_id, target_unit)) is None):
        raise SocialRuleError("El sector no está disponible en esta comunidad.")
    if not body and scripture_id is None and not image_only:
        raise SocialRuleError("La publicación debe tener contenido.")
    post = Post(author_account_id=author_id, unit_id=target_unit, body=body, scripture_id=scripture_id,
                sector_id=sector_id, image_only=image_only, members_since=func.now() if audience == "members" else None)
    db.add(post)
    db.flush()
    notify_community_post(db, post)
    profile = db.scalar(select(UserProfile).where(UserProfile.account_id == author_id))
    return post, profile


def list_unit_feed(
    db: Session, *, viewer_id: uuid.UUID, limit: int, before: datetime | None = None,
    before_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None, friends_only: bool = False, mine_scriptures: bool = False,
    sector_id: uuid.UUID | None = None,
):
    if (before is None) != (before_id is None):
        raise SocialRuleError("Both cursor values must be provided together.")

    query = visible_posts(viewer_id).add_columns(UserProfile).outerjoin(
        UserProfile, UserProfile.account_id == Post.author_account_id
    )
    if mine_scriptures:
        query = query.where(Post.author_account_id == viewer_id, Post.scripture_id.is_not(None))
    elif friends_only:
        query = query.where(Post.unit_id.is_(None), original_personal_audience(viewer_id))
    else:
        direct_unit = _active_direct_unit(db, viewer_id)
        query = query.where(Post.unit_id == (unit_id or direct_unit))
    if sector_id is not None:
        if unit_id is None or friends_only or mine_scriptures or db.scalar(sector_in_unit(sector_id, unit_id)) is None:
            raise SocialRuleError("El sector no está disponible en esta comunidad.")
        if not db.scalar(select(has_unit_access(viewer_id, unit_id))):
            raise SocialRuleError("La comunidad no está disponible.")
        query = query.where(Post.sector_id == sector_id)
    elif not friends_only and not mine_scriptures:
        query = query.where(Post.sector_id.is_(None))
    if before is not None and before_id is not None:
        query = query.where(
            or_(Post.created_at < before, and_(Post.created_at == before, Post.id < before_id))
        )
    return list(db.execute(query.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit)))


def list_profile_posts(
    db: Session, *, viewer_id: uuid.UUID, author_id: uuid.UUID, limit: int, photos_only: bool,
    before: datetime | None = None, before_id: uuid.UUID | None = None,
):
    query = (visible_posts(viewer_id).add_columns(UserProfile)
             .outerjoin(UserProfile, UserProfile.account_id == Post.author_account_id)
             .where(Post.author_account_id == author_id))
    if photos_only:
        query = query.where(select(MediaAsset.id).where(MediaAsset.post_id == Post.id,
                                                         MediaAsset.purpose == "post_image").exists())
    created = Post.created_at
    cursor_date = before
    if db.get_bind().dialect.name == "sqlite":
        # SQLite's default omits fractional seconds; explicit timestamps use six.
        stored = cast(Post.created_at, String)
        created = case((func.length(stored) == 19, stored.concat(".000000")), else_=stored)
        if before is not None:
            utc_before = before.astimezone(UTC).replace(tzinfo=None) if before.tzinfo is not None else before
            cursor_date = utc_before.isoformat(sep=" ", timespec="microseconds")
    if cursor_date is not None and before_id is not None:
        query = query.where(or_(created < cursor_date, and_(created == cursor_date, Post.id < before_id)))
    return list(db.execute(query.order_by(created.desc(), Post.id.desc()).limit(limit)))


def delete_own_post(db: Session, *, post_id: uuid.UUID, author_id: uuid.UUID) -> bool:
    post = db.scalar(
        select(Post).where(Post.id == post_id, Post.author_account_id == author_id).with_for_update()
    )
    if post is None:
        return False
    db.delete(post)
    db.flush()
    return True


def interaction_summaries(db: Session, *, post_ids: list[uuid.UUID], viewer_id: uuid.UUID) -> dict[uuid.UUID, dict]:
    if not post_ids:
        return {}
    comment_counts = dict(
        db.execute(
            select(Comment.post_id, func.count(Comment.id))
            .join(Account, Account.id == Comment.author_account_id)
            .join(Post, Post.id == Comment.post_id)
            .where(
                Comment.post_id.in_(post_ids),
                *visible_comment_conditions(viewer_id),
            )
            .group_by(Comment.post_id)
        ).all()
    )
    reaction_rows = db.execute(
        select(
            Reaction.post_id,
            func.count(Reaction.id),
            func.count(case((Reaction.account_id == viewer_id, 1))) > 0,
        )
        .join(Account, Account.id == Reaction.account_id)
        .join(Post, Post.id == Reaction.post_id)
        .where(
            Reaction.post_id.in_(post_ids),
            accounts_can_interact(viewer_id, Reaction.account_id),
            Account.status == AccountStatus.ACTIVE,
            can_access_post_scope(Reaction.account_id),
            visible_interaction_history(viewer_id, Reaction.account_id, Reaction.created_at),
        )
        .group_by(Reaction.post_id)
    ).all()
    summaries = {
        post_id: {"comment_count": int(comment_counts.get(post_id, 0)), "reaction_count": 0, "is_reacted": False}
        for post_id in post_ids
    }
    for post_id, count, reacted in reaction_rows:
        summaries[post_id]["reaction_count"] = int(count)
        summaries[post_id]["is_reacted"] = bool(reacted)
    return summaries


def list_post_comments(
    db: Session, *, post_id: uuid.UUID, viewer_id: uuid.UUID, limit: int = 50, latest: bool = False
) -> list[tuple[Comment, UserProfile | None]]:
    require_visible_post(db, post_id=post_id, viewer_id=viewer_id)
    order = (Comment.created_at.desc(), Comment.id.desc()) if latest else (Comment.created_at.asc(), Comment.id.asc())
    rows = db.execute(
        select(Comment, UserProfile)
        .join(Account, Account.id == Comment.author_account_id)
        .join(Post, Post.id == Comment.post_id)
        .outerjoin(UserProfile, UserProfile.account_id == Comment.author_account_id)
        .where(
            Comment.post_id == post_id,
            *visible_comment_conditions(viewer_id),
        )
        .order_by(*order)
        .limit(limit)
    )
    return list(rows)


def create_comment(
    db: Session, *, post_id: uuid.UUID, author_id: uuid.UUID, body: str
) -> tuple[Comment, UserProfile | None, Post]:
    if db.scalar(select(Account.posting_restricted).where(Account.id == author_id).with_for_update()):
        raise SocialRuleError("Tu cuenta tiene restringida la publicación de contenido.")
    post = require_visible_post(db, post_id=post_id, viewer_id=author_id, lock=True)
    comment = Comment(post_id=post_id, author_account_id=author_id, body=body)
    db.add(comment)
    db.flush()
    profile = db.scalar(select(UserProfile).where(UserProfile.account_id == author_id))
    return comment, profile, post


def delete_own_comment(db: Session, *, comment_id: uuid.UUID, author_id: uuid.UUID) -> bool:
    comment = db.scalar(
        select(Comment).where(Comment.id == comment_id, Comment.author_account_id == author_id).with_for_update()
    )
    if comment is None:
        return False
    require_visible_post(db, post_id=comment.post_id, viewer_id=author_id)
    db.delete(comment)
    db.flush()
    return True


def add_reaction(db: Session, *, post_id: uuid.UUID, account_id: uuid.UUID) -> None:
    post = require_visible_post(db, post_id=post_id, viewer_id=account_id)
    if post.author_account_id != account_id:
        # Match account deletion's account-first lock order before touching the post.
        db.scalar(select(Account.id).where(Account.id == post.author_account_id).with_for_update(read=True, key_share=True))
    post = require_visible_post(db, post_id=post_id, viewer_id=account_id, lock=True)
    values = {"post_id": post_id, "account_id": account_id}
    insert_reaction = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    reaction_id = db.scalar(insert_reaction(Reaction).values(**values).on_conflict_do_nothing(
        index_elements=["post_id", "account_id"],
    ).returning(Reaction.id))
    if reaction_id is not None:
        notify_reaction(db, post=post, reaction_id=reaction_id, actor_id=account_id)


def remove_reaction(db: Session, *, post_id: uuid.UUID, account_id: uuid.UUID) -> None:
    require_visible_post(db, post_id=post_id, viewer_id=account_id, lock=True)
    reaction = db.scalar(
        select(Reaction).where(Reaction.post_id == post_id, Reaction.account_id == account_id).with_for_update()
    )
    if reaction is not None:
        db.delete(reaction)
        db.flush()
