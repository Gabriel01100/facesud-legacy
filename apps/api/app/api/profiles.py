from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, require_csrf
from app.api.schemas.profile import (
    CommunityProfileResponse, MissionDetails, PresentationFields, ProfilePresentation, ProfileResponse, ProfileUpdateRequest,
)
from app.core.config import settings
from app.core.database import get_db
from app.friends.policy import are_friends
from app.friends.service import accepted_friend_account
from app.media.images import InvalidImageError
from app.media.storage import MediaStorageError, get_media_storage
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import UserSession
from app.models.profile import UserProfile
from app.profiles.avatar_service import (
    AvatarRuleError,
    delete_profile_avatar,
    get_profile_avatar,
    read_profile_avatar,
    replace_profile_avatar,
)
from app.profiles.service import get_community_profile, get_profile_for_owner, update_profile_for_owner
from app.social.content import TargetKind, visible_content_author
from app.social.service import SocialRuleError

router = APIRouter(prefix="/api/v1/profile", tags=["profiles"])


def _display_profile(profile, avatar_url: str | None, *, share_presentation: bool = False) -> CommunityProfileResponse:
    mission = None
    if profile and profile.mission_place and profile.mission_start and profile.mission_end:
        mission = MissionDetails(place=profile.mission_place, start=profile.mission_start, end=profile.mission_end)
    return CommunityProfileResponse(
        display_name=profile.display_name if profile else None,
        username=profile.username if profile else None,
        bio=profile.bio if profile else None,
        avatar_url=avatar_url,
        calling=profile.calling if profile else None,
        member_label=profile.member_label if profile else "member",
        mission=mission,
        presentation=(PresentationFields.model_validate(profile)
                      if profile and share_presentation and profile.presentation_visibility == "friends" else None),
    )


def _response(profile, account, db: Session) -> ProfileResponse:
    approved_unit = db.scalar(
        select(OrganizationUnit)
        .join(UnitMembership, UnitMembership.unit_id == OrganizationUnit.id)
        .where(
            UnitMembership.account_id == account.id,
            UnitMembership.status == MembershipStatus.APPROVED,
            OrganizationUnit.status == UnitStatus.ACTIVE,
        )
        .order_by(UnitMembership.requested_at, UnitMembership.id)
        .limit(1)
    )
    avatar = get_profile_avatar(db, account.id)
    return ProfileResponse(
        **_display_profile(profile, "/api/v1/profile/me/avatar" if avatar else None).model_dump(exclude={"presentation"}),
        presentation=ProfilePresentation.model_validate(profile) if profile else None,
        account_created_at=account.created_at,
        community_unit=(
            {"name": approved_unit.name, "kind": approved_unit.unit_type.value}
            if approved_unit is not None else None
        ),
    )


@router.get("/me", response_model=ProfileResponse)
def get_my_profile(
    response: Response,
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Cookie"
    try:
        profile, account = get_profile_for_owner(db, session.account_id)
    except LookupError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required") from None
    return _response(profile, account, db)


@router.patch("/me", response_model=ProfileResponse)
def update_my_profile(
    data: ProfileUpdateRequest,
    response: Response,
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Cookie"
    try:
        profile, account = update_profile_for_owner(
            db,
            session.account_id,
            changes=data.model_dump(exclude_unset=True),
        )
    except LookupError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required") from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is unavailable.",
        ) from None
    return _response(profile, account, db)


@router.post("/me/avatar", status_code=status.HTTP_201_CREATED)
async def upload_my_avatar(
    file: UploadFile = File(...),
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
    storage=Depends(get_media_storage),
):
    content = await file.read(settings.media_max_upload_bytes + 1)
    await file.close()
    if len(content) > settings.media_max_upload_bytes:
        raise HTTPException(status_code=413, detail="Image exceeds the upload size limit.")
    try:
        replace_profile_avatar(db, storage, account_id=session.account_id, raw_content=content)
    except InvalidImageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except AvatarRuleError:
        raise HTTPException(status_code=404, detail="Profile not found.") from None
    except MediaStorageError:
        raise HTTPException(status_code=503, detail="Media storage is temporarily unavailable.") from None
    return {"avatar_url": "/api/v1/profile/me/avatar"}


@router.get("/me/avatar")
def get_my_avatar(
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
    storage=Depends(get_media_storage),
):
    return _avatar_response(db, storage, session.account_id)


def _avatar_response(db: Session, storage, account_id: UUID) -> Response:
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


@router.delete("/me/avatar", status_code=status.HTTP_204_NO_CONTENT)
def remove_my_avatar(
    session: UserSession = Depends(require_csrf),
    db: Session = Depends(get_db),
    storage=Depends(get_media_storage),
):
    try:
        delete_profile_avatar(db, storage, account_id=session.account_id)
    except AvatarRuleError:
        raise HTTPException(status_code=404, detail="Profile not found.") from None
    except MediaStorageError:
        raise HTTPException(status_code=503, detail="Media storage is temporarily unavailable.") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT, headers={"Cache-Control": "no-store", "Vary": "Cookie"})


@router.get("/from-content/{kind}/{content_id}", response_model=CommunityProfileResponse)
def get_profile_from_content(
    kind: TargetKind,
    content_id: UUID,
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> CommunityProfileResponse:
    try:
        author_id, profile = get_community_profile(
            db, viewer_id=session.account_id, kind=kind, content_id=content_id
        )
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Profile not found.") from None
    profile_path = f"/api/v1/profile/from-content/{kind}/{content_id}"
    share_presentation = bool(profile and profile.presentation_visibility == "friends" and db.scalar(
        select(are_friends(session.account_id, author_id)),
    ))
    return _display_profile(profile, f"{profile_path}/avatar" if get_profile_avatar(db, author_id) else None,
                            share_presentation=share_presentation)


@router.get("/from-content/{kind}/{content_id}/avatar")
def get_community_avatar(
    kind: TargetKind, content_id: UUID, session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db), storage=Depends(get_media_storage),
) -> Response:
    try:
        author_id, _ = visible_content_author(
            db, kind=kind, target_id=content_id, viewer_id=session.account_id, lock=False
        )
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Profile avatar not found.") from None
    return _avatar_response(db, storage, author_id)

def _require_friend(db: Session, viewer_id: UUID, friendship_id: UUID) -> UUID:
    author_id = accepted_friend_account(db, viewer_id=viewer_id, friendship_id=friendship_id)
    if author_id is None:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return author_id


@router.get("/from-friend/{friendship_id}", response_model=CommunityProfileResponse)
def get_friend_profile(
    friendship_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db),
) -> CommunityProfileResponse:
    author_id = _require_friend(db, session.account_id, friendship_id)
    profile = db.scalar(select(UserProfile).where(UserProfile.account_id == author_id))
    avatar = get_profile_avatar(db, author_id)
    avatar_url = f"/api/v1/profile/from-friend/{friendship_id}/avatar" if avatar else None
    return _display_profile(profile, avatar_url, share_presentation=True)


@router.get("/from-friend/{friendship_id}/avatar")
def get_friend_avatar(
    friendship_id: UUID, session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db), storage=Depends(get_media_storage),
) -> Response:
    return _avatar_response(db, storage, _require_friend(db, session.account_id, friendship_id))
