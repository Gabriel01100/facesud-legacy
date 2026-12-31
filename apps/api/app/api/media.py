import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_passive_session, require_csrf
from app.api.media_responses import serve_media
from app.api.post_responses import public_media
from app.api.schemas.media import PostMediaResponse
from app.core.config import settings
from app.core.database import db_session
from app.media.images import InvalidImageError
from app.media.service import MediaRuleError, upload_post_image, visible_post_asset
from app.media.storage import MediaStorageError, get_media_storage
from app.models.identity import UserSession

router = APIRouter(prefix="/api/v1/social", tags=["social media"])


@router.post(
    "/posts/{post_id}/media",
    response_model=PostMediaResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_post_media(
    post_id: uuid.UUID,
    file: UploadFile = File(...),
    session: UserSession = Depends(require_csrf),
    db: Session = db_session,
    storage=Depends(get_media_storage),
):
    with file.file as source:
        content = source.read(settings.media_max_upload_bytes + 1)
    if len(content) > settings.media_max_upload_bytes:
        raise HTTPException(status_code=413, detail="Image exceeds the upload size limit.")
    try:
        asset = upload_post_image(
            db, storage, post_id=post_id, account_id=session.account_id, raw_content=content
        )
    except InvalidImageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except MediaRuleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
    except MediaStorageError:
        raise HTTPException(status_code=503, detail="Media storage is temporarily unavailable.") from None
    return public_media(asset)


@router.get("/media/{media_id}")
@router.head("/media/{media_id}", include_in_schema=False)
def get_post_media(
    media_id: uuid.UUID,
    request: Request,
    session: UserSession = Depends(get_passive_session),
    db: Session = db_session,
    storage=Depends(get_media_storage),
):
    try:
        asset = visible_post_asset(db, media_id=media_id, account_id=session.account_id)
        return serve_media(request, storage, asset)
    except MediaRuleError:
        raise HTTPException(status_code=404, detail="Media not found.") from None
    except MediaStorageError:
        raise HTTPException(status_code=503, detail="Media storage is temporarily unavailable.") from None
