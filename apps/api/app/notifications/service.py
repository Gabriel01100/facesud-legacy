from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import String, Uuid, and_, case, cast, func, literal, null, or_, select, union_all, update
from sqlalchemy.orm import Session

from app.friends.service import visible_connections
from app.messaging.service import visible_requests
from app.models.comment_notification import CommentNotification
from app.models.community import CommunityPostPreference, MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.friendship import Friendship
from app.models.identity import Account, AccountStatus
from app.models.message_request import MessageRequest
from app.models.post import Post
from app.models.post_notification import PostNotification
from app.models.private_message import PrivateMessage
from app.models.reaction import Reaction
from app.models.request_notification import RequestNoticeKind as Kind
from app.models.request_notification import RequestNotification
from app.safety.policy import accounts_can_interact
from app.social.visibility import can_access_post_scope, visible_comments_on_own_posts, visible_interaction_history


def notify_post_author(db: Session, *, comment_id: UUID, author_id: UUID, recipient_id: UUID) -> None:
    if author_id != recipient_id:
        db.add(CommentNotification(recipient_id=recipient_id, comment_id=comment_id))


def _visible_comments(recipient_id: UUID):
    comments = visible_comments_on_own_posts(recipient_id).subquery()
    return (
        select(
            CommentNotification.id, CommentNotification.created_at, CommentNotification.read_at,
            literal("comment").label("kind"), comments.c.post_id,
            cast(null(), Uuid).label("conversation_id"), cast(null(), String).label("unit_name"),
        )
        .join(comments, comments.c.comment_id == CommentNotification.comment_id)
        .where(CommentNotification.recipient_id == recipient_id)
    )


def _visible_requests(recipient_id: UUID, can_review_community: bool):
    notice = RequestNotification
    messaging = visible_requests(recipient_id).where(
        MessageRequest.id == notice.message_request_id,
        or_(
            and_(notice.kind == Kind.MESSAGE_REQUEST,
                 MessageRequest.sender_id != recipient_id, MessageRequest.accepted_at.is_(None)),
            and_(notice.kind == Kind.MESSAGE_ACCEPTED,
                 MessageRequest.sender_id == recipient_id, MessageRequest.accepted_at.is_not(None)),
        ),
    ).exists()
    friends = visible_connections(recipient_id).where(
        Friendship.id == notice.friendship_id,
        or_(
            and_(notice.kind == Kind.FRIEND_REQUEST,
                 Friendship.requester_id != recipient_id, Friendship.accepted_at.is_(None)),
            and_(notice.kind == Kind.FRIEND_ACCEPTED,
                 Friendship.requester_id == recipient_id, Friendship.accepted_at.is_not(None)),
        ),
    ).exists()
    community = [
        and_(notice.kind == Kind.COMMUNITY_ACCEPTED,
             UnitMembership.status == MembershipStatus.APPROVED, UnitMembership.account_id == recipient_id),
        and_(notice.kind == Kind.COMMUNITY_REJECTED,
             UnitMembership.status == MembershipStatus.REJECTED, UnitMembership.account_id == recipient_id),
        and_(notice.kind == Kind.COMMUNITY_NEEDS_INFO, UnitMembership.status == MembershipStatus.PENDING,
             UnitMembership.review_stage == "needs_info", UnitMembership.account_id == recipient_id),
    ]
    if can_review_community:
        community.append(and_(
            notice.kind == Kind.COMMUNITY_REQUEST,
            UnitMembership.status == MembershipStatus.PENDING,
            UnitMembership.account_id != recipient_id,
            select(Account.id).where(
                Account.id == UnitMembership.account_id, Account.status == AccountStatus.ACTIVE,
            ).exists(),
        ))
    return (
        select(
            notice.id, notice.created_at, notice.read_at, cast(notice.kind, String).label("kind"),
            cast(null(), Uuid).label("post_id"),
            case((notice.kind == Kind.MESSAGE_ACCEPTED, notice.message_request_id)).label("conversation_id"),
            OrganizationUnit.name.label("unit_name"),
        )
        .outerjoin(UnitMembership, UnitMembership.id == notice.membership_id)
        .outerjoin(OrganizationUnit, OrganizationUnit.id == UnitMembership.unit_id)
        .where(
            notice.recipient_id == recipient_id,
            or_(messaging, friends, and_(OrganizationUnit.status == UnitStatus.ACTIVE, or_(*community))),
        )
    )


def _active_account(account_id):
    return select(Account.id).where(Account.id == account_id, Account.status == AccountStatus.ACTIVE).exists()


def _visible_post_activity(recipient_id: UUID):
    notice = PostNotification
    return (
        select(
            notice.id, notice.created_at, notice.read_at,
            case((notice.reaction_id.is_not(None), "reaction"), else_="community_post").label("kind"),
            notice.post_id, cast(null(), Uuid).label("conversation_id"), OrganizationUnit.name.label("unit_name"),
        )
        .select_from(notice)
        .join(Post, Post.id == notice.post_id)
        .outerjoin(Reaction, Reaction.id == notice.reaction_id)
        .outerjoin(OrganizationUnit, OrganizationUnit.id == Post.unit_id)
        .outerjoin(CommunityPostPreference, and_(
            CommunityPostPreference.unit_id == Post.unit_id, CommunityPostPreference.account_id == recipient_id,
        ))
        .where(
            notice.recipient_id == recipient_id,
            Post.hidden_at.is_(None),
            _active_account(Post.author_account_id),
            can_access_post_scope(recipient_id),
            or_(
                and_(notice.reaction_id.is_not(None), Post.author_account_id == recipient_id,
                     _active_account(Reaction.account_id), accounts_can_interact(recipient_id, Reaction.account_id),
                     can_access_post_scope(Reaction.account_id),
                     visible_interaction_history(recipient_id, Reaction.account_id, Reaction.created_at)),
                and_(notice.reaction_id.is_(None), notice.created_at >= CommunityPostPreference.enabled_at,
                     accounts_can_interact(recipient_id, Post.author_account_id)),
            ),
        )
    )


def _visible_messages(recipient_id: UUID):
    chat = visible_requests(recipient_id).where(MessageRequest.accepted_at.is_not(None)).subquery()
    return (
        select(
            PrivateMessage.id, PrivateMessage.created_at,
            func.coalesce(PrivateMessage.read_at, PrivateMessage.notice_read_at).label("read_at"),
            literal("message").label("kind"), cast(null(), Uuid).label("post_id"),
            PrivateMessage.request_id.label("conversation_id"), cast(null(), String).label("unit_name"),
        )
        .select_from(PrivateMessage)
        .join(chat, chat.c.id == PrivateMessage.request_id)
        .where(PrivateMessage.sender_id != recipient_id)
    )


def workspace_activity(db: Session, *, recipient_id: UUID, can_review_community: bool):
    comments = _visible_comments(recipient_id).where(CommentNotification.read_at.is_(None)).exists()
    requests = _visible_requests(recipient_id, can_review_community).where(RequestNotification.read_at.is_(None)).exists()
    posts = _visible_post_activity(recipient_id).where(PostNotification.read_at.is_(None)).exists()
    message_notices = _visible_messages(recipient_id).where(
        PrivateMessage.read_at.is_(None), PrivateMessage.notice_read_at.is_(None),
    ).exists()
    friendship_requests = visible_connections(recipient_id).where(
        Friendship.accepted_at.is_(None), Friendship.requester_id != recipient_id,
    ).exists()
    unread_message = select(PrivateMessage.id).where(
        PrivateMessage.request_id == MessageRequest.id, PrivateMessage.sender_id != recipient_id,
        PrivateMessage.read_at.is_(None),
    ).exists()
    messages = visible_requests(recipient_id).where(MessageRequest.accepted_at.is_not(None), unread_message).exists()
    return db.execute(select(
        or_(comments, requests, posts, message_notices).label("unread_notifications"),
        friendship_requests.label("pending_friend_requests"),
        messages.label("unread_messages"),
    )).mappings().one()


def list_notifications(
    db: Session, *, recipient_id: UUID, can_review_community: bool, limit: int,
    before: datetime | None, before_id: UUID | None,
):
    inbox = union_all(
        _visible_comments(recipient_id), _visible_requests(recipient_id, can_review_community),
        _visible_post_activity(recipient_id), _visible_messages(recipient_id),
    ).subquery()
    query = select(inbox)
    if before is not None and before_id is not None:
        before = before.astimezone(UTC)
        query = query.where(
            or_(inbox.c.created_at < before, and_(inbox.c.created_at == before, inbox.c.id < before_id))
        )
    return list(db.execute(query.order_by(inbox.c.created_at.desc(), inbox.c.id.desc()).limit(limit)))


def mark_read(
    db: Session, *, recipient_id: UUID, notification_ids: list[UUID], can_review_community: bool,
) -> bool:
    requests = _visible_requests(recipient_id, can_review_community)
    comments = _visible_comments(recipient_id)
    matched = False
    for model, query, read_field in (
        (CommentNotification, comments, CommentNotification.read_at),
        (RequestNotification, requests, RequestNotification.read_at),
        (PostNotification, _visible_post_activity(recipient_id), PostNotification.read_at),
        (PrivateMessage, _visible_messages(recipient_id), PrivateMessage.notice_read_at),
    ):
        visible = query.with_only_columns(model.id)
        result = db.execute(
            update(model)
            .where(model.id.in_(notification_ids), model.id.in_(visible))
            .values({read_field: func.coalesce(read_field, func.now())})
            .returning(model.id)
        )
        matched = bool(result.scalars().all()) or matched
    return matched
