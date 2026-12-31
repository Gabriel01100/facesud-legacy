from datetime import UTC
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.media import PostMediaResponse
from app.api.schemas.posts import PostAuthorResponse, PostResponse
from app.api.schemas.scripture import ScriptureItem
from app.media.service import list_post_media
from app.models.media import MediaAsset
from app.models.post import Post
from app.models.profile import UserProfile
from app.models.scripture import ScriptureReference
from app.profiles.avatar_service import accounts_with_avatar
from app.social.service import interaction_summaries


def post_response(
    post: Post, profile: UserProfile | None, viewer_id: UUID, summary: dict | None = None,
    assets: list[MediaAsset] | None = None, has_avatar: bool = False, scripture: ScriptureReference | None = None,
) -> PostResponse:
    media = [(asset.purpose, public_media(asset)) for asset in assets or []]
    return PostResponse(
        id=post.id,
        sector_id=post.sector_id,
        body=post.body,
        scripture=ScriptureItem.from_reference(scripture) if scripture else None,
        created_at=post.created_at,
        updated_at=post.updated_at.replace(tzinfo=UTC) if post.updated_at.tzinfo is None else post.updated_at,
        is_mine=post.author_account_id == viewer_id,
        author=PostAuthorResponse(
            avatar_url=f"/api/v1/profile/from-content/post/{post.id}/avatar" if has_avatar else None,
            display_name=profile.visible_name if profile else None,
            username=profile.visible_username if profile else None,
        ),
        comment_count=(summary or {}).get("comment_count", 0),
        reaction_count=(summary or {}).get("reaction_count", 0),
        is_reacted=(summary or {}).get("is_reacted", False),
        images=[item for purpose, item in media if purpose == "post_image"],
        video=next((item for purpose, item in media if purpose == "post_video"), None),
    )


def public_media(asset: MediaAsset) -> PostMediaResponse:
    return PostMediaResponse(
        id=asset.id,
        url=f"/api/v1/social/media/{asset.id}",
        content_type=asset.content_type,
        byte_size=asset.byte_size,
        width=asset.width,
        height=asset.height,
        created_at=asset.created_at.replace(tzinfo=UTC) if asset.created_at.tzinfo is None else asset.created_at,
    )


def feed_items(db: Session, rows, viewer_id: UUID) -> list[PostResponse]:
    summaries = interaction_summaries(
        db, post_ids=[post.id for post, _ in rows], viewer_id=viewer_id
    )
    media_by_post = list_post_media(db, [post.id for post, _ in rows])
    avatars = accounts_with_avatar(db, {post.author_account_id for post, _ in rows})
    reference_ids = {post.scripture_id for post, _ in rows if post.scripture_id is not None}
    references = {reference.id: reference for reference in db.scalars(
        select(ScriptureReference).where(ScriptureReference.id.in_(reference_ids))
    )} if reference_ids else {}
    return [
        post_response(
            post, profile, viewer_id, summaries.get(post.id), media_by_post.get(post.id, []),
            post.author_account_id in avatars, references.get(post.scripture_id),
        )
        for post, profile in rows
    ]
