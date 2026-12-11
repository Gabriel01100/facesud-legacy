import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.media.images import normalize_image
import app.media.lifecycle  # noqa: F401 — register commit/rollback cleanup for all media purposes
from app.media.storage import MediaStorage, MediaStorageError
from app.models.identity import Account, AccountStatus
from app.models.media import MediaAsset
from app.models.post import Post
from app.social.service import SocialRuleError, require_visible_post, visible_posts


class MediaRuleError(Exception):
    def __init__(self, message: str, status_code: int = 404):
        super().__init__(message)
        self.status_code = status_code


def _visible_post_for_member(db: Session, *, post_id: uuid.UUID, account_id: uuid.UUID, lock: bool = False) -> Post:
    try:
        return require_visible_post(db, post_id=post_id, viewer_id=account_id, lock=lock)
    except SocialRuleError:
        raise MediaRuleError("Post not found.") from None


def _locked_owned_post(db: Session, post_id: uuid.UUID, account_id: uuid.UUID) -> Post:
    # Match the account-first lock order of avatar uploads and account removal.
    account = db.scalar(select(Account).where(
        Account.id == account_id, Account.status == AccountStatus.ACTIVE,
    ).with_for_update())
    if account is None:
        raise MediaRuleError("Post not found.")
    if account.posting_restricted:
        raise MediaRuleError("Tu cuenta tiene restringida la publicación de contenido.", status_code=403)
    post = db.scalar(visible_posts(account_id).where(
        Post.id == post_id, Post.author_account_id == account_id,
    ).with_for_update(of=Post))
    if post is None:
        raise MediaRuleError("Post not found.")
    return post


def upload_post_image(
    db: Session,
    storage: MediaStorage,
    *,
    post_id: uuid.UUID,
    account_id: uuid.UUID,
    raw_content: bytes,
) -> MediaAsset:
    post = _locked_owned_post(db, post_id, account_id)
    current_count = db.scalar(select(func.count(MediaAsset.id)).where(MediaAsset.post_id == post_id)) or 0
    if current_count >= settings.media_max_post_images:
        raise MediaRuleError("The post has reached its image limit.", status_code=409)
    asset = store_post_image(db, storage, post, normalize_image(raw_content))
    post.updated_at = datetime.now(UTC)
    return asset


def revise_post(
    db: Session, storage: MediaStorage, *, post_id: uuid.UUID, account_id: uuid.UUID,
    version: datetime, body: str, keep_ids: list[uuid.UUID], images: list[tuple[bytes, int, int]],
) -> Post:
    post = _locked_owned_post(db, post_id, account_id)
    stored_version = post.updated_at
    if stored_version.tzinfo is None:
        stored_version = stored_version.replace(tzinfo=UTC)
    if stored_version != version:
        raise MediaRuleError("La publicación cambió. Volvé a abrir la edición para ver la versión actual.", 409)

    assets = list_post_media(db, [post_id])[post_id]
    kept = set(keep_ids)
    if len(kept) != len(keep_ids) or not kept.issubset({asset.id for asset in assets}):
        raise MediaRuleError("La selección de fotos no es válida.", 422)
    count = len(kept) + len(images)
    if count > settings.media_max_post_images:
        raise MediaRuleError(f"Podés adjuntar hasta {settings.media_max_post_images} fotos por publicación.", 422)
    if not body and not count and post.scripture_id is None:
        raise MediaRuleError("Agregá texto o al menos una foto.", 422)

    post.body = body
    post.image_only = not body and count > 0
    post.updated_at = datetime.now(UTC)
    for asset in assets:
        if asset.id not in kept:
            db.info.setdefault("media_pending_deletes", []).append((storage, asset.storage_key))
            db.delete(asset)
    for image in images:
        store_post_image(db, storage, post, image)
    db.flush()
    return post


def store_post_image(
    db: Session, storage: MediaStorage, post: Post, image: tuple[bytes, int, int],
) -> MediaAsset:
    """Attach an already normalized image to a post authorized by the caller."""
    normalized, width, height = image
    key = f"{uuid.uuid4().hex}.webp"
    storage.put(key, normalized, "image/webp")
    db.info.setdefault("media_pending_uploads", []).append((storage, key))
    asset = MediaAsset(
        owner_account_id=post.author_account_id, post_id=post.id, storage_key=key, purpose="post_image",
        content_type="image/webp", byte_size=len(normalized), width=width, height=height, created_at=datetime.now(UTC),
    )
    db.add(asset)
    db.flush()
    return asset


def list_post_media(db: Session, post_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[MediaAsset]]:
    if not post_ids:
        return {}
    assets = db.scalars(
        select(MediaAsset)
        .where(MediaAsset.post_id.in_(post_ids), MediaAsset.purpose == "post_image")
        .order_by(MediaAsset.created_at.asc(), MediaAsset.id.asc())
    ).all()
    result: dict[uuid.UUID, list[MediaAsset]] = {post_id: [] for post_id in post_ids}
    for asset in assets:
        result[asset.post_id].append(asset)
    return result


def read_post_image(
    db: Session,
    storage: MediaStorage,
    *,
    media_id: uuid.UUID,
    account_id: uuid.UUID,
) -> tuple[MediaAsset, bytes]:
    asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == media_id, MediaAsset.purpose == "post_image")
    )
    if asset is None:
        raise MediaRuleError("Media not found.")
    _visible_post_for_member(db, post_id=asset.post_id, account_id=account_id)
    return asset, storage.get(asset.storage_key)


def read_image_for_review(
    db: Session, storage: MediaStorage, *, unit_id: uuid.UUID | None, post_id: uuid.UUID, media_id: uuid.UUID
) -> bytes:
    key = db.scalar(
        select(MediaAsset.storage_key)
        .join(Post, Post.id == MediaAsset.post_id)
        .where(
            MediaAsset.id == media_id,
            MediaAsset.purpose == "post_image",
            Post.id == post_id,
            Post.unit_id == unit_id,
        )
    )
    if key is None:
        raise MediaRuleError("Media not found.")
    return storage.get(key)


def delete_post_images_for_owner(
    db: Session,
    storage: MediaStorage,
    *,
    post_id: uuid.UUID,
    account_id: uuid.UUID,
) -> bool:
    post = db.scalar(
        select(Post)
        .where(Post.id == post_id, Post.author_account_id == account_id)
        .with_for_update(of=Post)
    )
    if post is None:
        return False
    assets = db.scalars(select(MediaAsset).where(MediaAsset.post_id == post_id)).all()
    pending = db.info.setdefault("media_pending_deletes", [])
    pending.extend((storage, asset.storage_key) for asset in assets)
    return True
