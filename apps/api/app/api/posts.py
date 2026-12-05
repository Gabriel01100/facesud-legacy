import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import AwareDatetime, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, require_csrf
from app.api.schemas.posts import (
    FeedResponse, HomeFeedCursor, HomeFeedResponse, PostAuthorResponse, PostCreateRequest, PostDraft,
    PostResponse,
)
from app.api.schemas.media import PostMediaResponse
from app.api.schemas.scripture import ScriptureItem
from app.community.access import has_active_membership
from app.core.config import settings
from app.core.database import get_db
from app.models.identity import UserSession
from app.models.post import Post
from app.models.media import MediaAsset
from app.media.images import InvalidImageError, normalize_image
from app.media.service import list_post_media, delete_post_images_for_owner, store_post_image
from app.media.storage import MediaStorage, MediaStorageError, get_media_storage
from app.models.profile import UserProfile
from app.models.scripture import ScriptureReference
from app.profiles.avatar_service import accounts_with_avatar
from app.social.home_feed import list_home_feed
from app.social.service import (
    SocialRuleError, create_post, delete_own_post, interaction_summaries, list_unit_feed, require_visible_post,
)

from app.social.visibility import PostAudience

router = APIRouter(prefix="/api/v1/social", tags=["social"])


def _post_response(
    post: Post, profile: UserProfile | None, viewer_id: uuid.UUID, summary: dict | None = None,
    images: list[MediaAsset] | None = None, has_avatar: bool = False, scripture: ScriptureReference | None = None,
) -> PostResponse:
    return PostResponse(
        id=post.id,
        sector_id=post.sector_id,
        body=post.body,
        scripture=ScriptureItem.from_reference(scripture) if scripture else None,
        created_at=post.created_at,
        is_mine=post.author_account_id == viewer_id,
        author=PostAuthorResponse(
            avatar_url=f"/api/v1/profile/from-content/post/{post.id}/avatar" if has_avatar else None,
            display_name=profile.display_name if profile and profile.display_name else None,
            username=profile.username if profile and profile.username else None,
        ),
        comment_count=(summary or {}).get("comment_count", 0),
        reaction_count=(summary or {}).get("reaction_count", 0),
        is_reacted=(summary or {}).get("is_reacted", False),
        images=[
            PostMediaResponse(
                id=asset.id,
                url=f"/api/v1/social/media/{asset.id}",
                content_type=asset.content_type,
                byte_size=asset.byte_size,
                width=asset.width,
                height=asset.height,
                created_at=asset.created_at,
            )
            for asset in (images or [])
        ],
    )


def _feed_items(db: Session, rows, viewer_id: uuid.UUID) -> list[PostResponse]:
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
        _post_response(
            post, profile, viewer_id, summaries.get(post.id), media_by_post.get(post.id, []),
            post.author_account_id in avatars, references.get(post.scripture_id),
        )
        for post, profile in rows
    ]


@router.get("/home-feed", response_model=HomeFeedResponse)
def get_home_feed(
    response: Response,
    limit: int = Query(default=20, ge=1, le=50),
    as_of: AwareDatetime | None = None,
    before_score: int | None = Query(default=None, ge=0, le=15),
    before: AwareDatetime | None = None,
    before_id: uuid.UUID | None = None,
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Cookie"
    now = datetime.now(UTC)
    parts = (as_of, before_score, before, before_id)
    if any(value is not None for value in parts) and (
        as_of is None or before_score is None or before is None or before_id is None or not before <= as_of <= now
    ):
        raise HTTPException(422, "El cursor de Inicio no es válido.")
    anchor = as_of or now
    cursor = (before_score, before, before_id) if before_score is not None else None
    rows = list_home_feed(db, viewer_id=session.account_id, limit=limit + 1, as_of=anchor, before=cursor)
    next_cursor = None
    if len(rows) > limit:
        post, _, score = rows[limit - 1]
        created_at = post.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        next_cursor = HomeFeedCursor(as_of=anchor, before_score=score, before=created_at, before_id=post.id)
    items = _feed_items(db, [(post, profile) for post, profile, _ in rows[:limit]], session.account_id)
    return HomeFeedResponse(
        items=items, next_cursor=next_cursor,
        can_publish=bool(db.scalar(select(has_active_membership(session.account_id)))),
    )


@router.get("/feed", response_model=FeedResponse)
def get_feed(
    response: Response,
    limit: int = Query(default=20, ge=1, le=50),
    before: datetime | None = Query(default=None),
    before_id: uuid.UUID | None = Query(default=None),
    unit_id: uuid.UUID | None = None,
    sector_id: uuid.UUID | None = None,
    friends_only: bool = False,
    mine_scriptures: bool = False,
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Cookie"
    try:
        rows = list_unit_feed(
            db, viewer_id=session.account_id, limit=limit + 1, before=before, before_id=before_id,
            unit_id=unit_id, friends_only=friends_only, mine_scriptures=mine_scriptures, sector_id=sector_id
        )
    except SocialRuleError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from None
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = _feed_items(db, rows, session.account_id)
    last_item = items[-1] if items else None
    return FeedResponse(
        items=items,
        next_before=last_item.created_at if has_more and last_item else None,
        next_before_id=last_item.id if has_more and last_item else None,
    )


@router.get("/posts/{post_id}", response_model=PostResponse)
def get_post(
    post_id: uuid.UUID,
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> PostResponse:
    viewer_id = session.account_id
    try:
        post = require_visible_post(db, post_id=post_id, viewer_id=viewer_id)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Post not found.") from None
    profile = db.scalar(select(UserProfile).where(UserProfile.account_id == post.author_account_id))
    summaries = interaction_summaries(db, post_ids=[post_id], viewer_id=viewer_id)
    media = list_post_media(db, [post_id])
    avatars = accounts_with_avatar(db, {post.author_account_id})
    scripture = db.get(ScriptureReference, post.scripture_id) if post.scripture_id is not None else None
    return _post_response(post, profile, viewer_id, summaries.get(post_id), media.get(post_id), bool(avatars), scripture)


@router.post("/posts", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
def add_post(
    data: PostCreateRequest,
    response: Response,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Cookie"
    scripture = db.get(ScriptureReference, data.scripture_id) if data.scripture_id is not None else None
    if data.scripture_id is not None and scripture is None:
        raise HTTPException(422, "La referencia no está disponible.")
    try:
        post, profile = create_post(
            db, author_id=session.account_id, body=data.body, unit_id=data.unit_id, audience=data.audience,
            scripture_id=data.scripture_id, sector_id=data.sector_id,
        )
    except SocialRuleError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from None
    avatars = accounts_with_avatar(db, {post.author_account_id})
    return _post_response(post, profile, session.account_id, has_avatar=bool(avatars), scripture=scripture)


@router.post("/posts/with-images", response_model=PostResponse, status_code=201)
def add_post_with_images(
    images: Annotated[list[UploadFile], File()],
    body: Annotated[str, Form(max_length=2000)] = "",
    unit_id: Annotated[uuid.UUID | None, Form()] = None,
    sector_id: Annotated[uuid.UUID | None, Form()] = None,
    audience: Annotated[PostAudience, Form()] = "community",
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
    storage: MediaStorage = Depends(get_media_storage),
):
    if not 1 <= len(images) <= settings.media_max_post_images:
        raise HTTPException(422, f"Seleccioná entre 1 y {settings.media_max_post_images} imágenes.")
    try:
        draft = PostDraft(body=body, unit_id=unit_id, sector_id=sector_id, audience=audience)
    except ValidationError:
        raise HTTPException(422, "La comunidad o el sector seleccionado no es válido.") from None

    normalized = []
    for image in images:
        content = image.file.read(settings.media_max_upload_bytes + 1)
        if len(content) > settings.media_max_upload_bytes:
            raise HTTPException(413, "Una imagen supera el tamaño permitido.")
        try:
            normalized.append(normalize_image(content))
        except InvalidImageError:
            raise HTTPException(422, "Una imagen no es válida. Usá JPG, PNG o WebP.") from None
    try:
        post, profile = create_post(
            db, author_id=session.account_id, body=draft.body, unit_id=unit_id, sector_id=sector_id,
            audience=audience, image_only=not draft.body,
        )
        assets = [store_post_image(db, storage, post, image) for image in normalized]
    except SocialRuleError as exc:
        raise HTTPException(403, str(exc)) from None
    except MediaStorageError:
        raise HTTPException(503, "No se pudieron guardar las imágenes. Intentá nuevamente.") from None

    avatars = accounts_with_avatar(db, {post.author_account_id})
    return _post_response(post, profile, session.account_id, images=assets, has_avatar=bool(avatars))


@router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_post(
    post_id: uuid.UUID,
    response: Response,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
    storage=Depends(get_media_storage),
):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Cookie"
    deleted_media = delete_post_images_for_owner(
        db, storage, post_id=post_id, account_id=session.account_id
    )
    if not deleted_media or not delete_own_post(db, post_id=post_id, author_id=session.account_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")
