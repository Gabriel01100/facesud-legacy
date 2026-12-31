from uuid import UUID

from fastapi import HTTPException, Response
from sqlalchemy.orm import Session

from app.media.storage import MediaStorage, MediaStorageError
from app.profiles.avatar_service import AvatarRuleError, read_profile_avatar


def avatar_response(db: Session, storage: MediaStorage, account_id: UUID) -> Response:
    try:
        avatar, content = read_profile_avatar(db, storage, account_id=account_id)
    except AvatarRuleError:
        raise HTTPException(status_code=404, detail="Profile avatar not found.") from None
    except MediaStorageError:
        raise HTTPException(status_code=503, detail="Media storage is temporarily unavailable.") from None
    return Response(
        content=content,
        media_type="image/webp",
        headers={
            "Cache-Control": "private, no-store",
            "Vary": "Cookie",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'inline; filename="{avatar.id}.webp"',
        },
    )
