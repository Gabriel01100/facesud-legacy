from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.avatar_response import avatar_response
from app.api.dependencies.identity import get_current_session, get_passive_session, require_csrf
from app.api.post_responses import feed_items
from app.api.schemas.moderation import ReportReasonDraft
from app.api.schemas.posts import FeedResponse
from app.api.schemas.profile import (
    CommunityProfileResponse, MissionDetails, PresentationFields, ProfileResponse, ProfileUpdateRequest,
)
from app.api.schemas.scripture import CollectionItem
from app.community.access import share_community
from app.core.config import settings
from app.core.database import db_session
from app.friends.policy import are_friends
from app.friends.service import (
    FriendshipRuleError, accept_request as accept_friendship, accepted_friend_account, friendship_between,
    request_friendship_with,
)
from app.messaging.service import message_request_between, recipient_available, request_contact_with
from app.media.images import InvalidImageError
from app.media.storage import MediaStorageError, get_media_storage
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import UserSession
from app.models.profile import UserProfile
from app.models.scripture import ScriptureCollection
from app.moderation.service import ModerationError, report_visible_account
from app.profiles.avatar_service import (
    AvatarRuleError,
    accounts_with_avatar,
    delete_profile_avatar,
    get_profile_avatar,
    replace_profile_avatar,
)
from app.profiles.service import (
    directory_profiles, get_community_profile, get_profile_for_owner, people_search_history, search_people,
    suggested_people, update_people_search_history, update_profile_for_owner,
)
from app.social.content import TargetKind, visible_content_author
from app.social.service import SocialRuleError, list_profile_posts
from app.spiritual.service import public_collections

router = APIRouter(prefix="/api/v1/profile", tags=["profiles"])
ProfileSource = Literal["post", "comment", "friend", "person"]


def _display_profile(
    profile, avatar_url: str | None, *, show_details: bool = True, owner: bool = False,
) -> CommunityProfileResponse:
    details = profile if show_details else None
    mission = None
    if details and details.mission_place and details.mission_start and details.mission_end:
        mission = MissionDetails(place=details.mission_place, start=details.mission_start, end=details.mission_end)
    presentation = PresentationFields.model_validate(details) if details else None
    return CommunityProfileResponse(
        display_name=(profile.display_name if owner else profile.visible_name) if profile else None,
        username=(profile.username if owner else profile.visible_username) if profile else None,
        bio=details.bio if details else None,
        avatar_url=avatar_url,
        calling=details.calling if details else None,
        member_label=details.member_label if details else "member",
        mission=mission,
        presentation=presentation if presentation and presentation.model_dump(exclude_none=True) else None,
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
        **_display_profile(profile, "/api/v1/profile/me/avatar" if avatar else None, owner=True).model_dump(),
        identity_display=profile.identity_display if profile else "both",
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
    db: Session = db_session,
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
    db: Session = db_session,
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
def upload_my_avatar(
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
    db: Session = db_session,
    storage=Depends(get_media_storage),
):
    return avatar_response(db, storage, session.account_id)


@router.delete("/me/avatar", status_code=status.HTTP_204_NO_CONTENT)
def remove_my_avatar(
    session: UserSession = Depends(require_csrf),
    db: Session = db_session,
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
    db: Session = db_session,
) -> CommunityProfileResponse:
    try:
        author_id, profile, show_details = get_community_profile(
            db, viewer_id=session.account_id, kind=kind, content_id=content_id
        )
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Profile not found.") from None
    profile_path = f"/api/v1/profile/from-content/{kind}/{content_id}"
    avatar_url = f"{profile_path}/avatar" if get_profile_avatar(db, author_id) else None
    return _display_profile(profile, avatar_url, show_details=show_details)


@router.get("/from-content/{kind}/{content_id}/avatar")
def get_community_avatar(
    kind: TargetKind, content_id: UUID, session: UserSession = Depends(get_current_session),
    db: Session = db_session, storage=Depends(get_media_storage),
) -> Response:
    try:
        author_id, _ = visible_content_author(
            db, kind=kind, target_id=content_id, viewer_id=session.account_id, lock=False
        )
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Profile avatar not found.") from None
    return avatar_response(db, storage, author_id)

def _require_friend(db: Session, viewer_id: UUID, friendship_id: UUID) -> UUID:
    author_id = accepted_friend_account(db, viewer_id=viewer_id, friendship_id=friendship_id)
    if author_id is None:
        raise HTTPException(status_code=404, detail="Profile not found.")
    return author_id


@router.get("/from-friend/{friendship_id}", response_model=CommunityProfileResponse)
def get_friend_profile(
    friendship_id: UUID, session: UserSession = Depends(get_current_session), db: Session = db_session,
) -> CommunityProfileResponse:
    author_id = _require_friend(db, session.account_id, friendship_id)
    profile = db.scalar(select(UserProfile).where(UserProfile.account_id == author_id))
    avatar = get_profile_avatar(db, author_id)
    avatar_url = f"/api/v1/profile/from-friend/{friendship_id}/avatar" if avatar else None
    return _display_profile(profile, avatar_url)


@router.get("/from-friend/{friendship_id}/avatar")
def get_friend_avatar(
    friendship_id: UUID, session: UserSession = Depends(get_current_session),
    db: Session = db_session, storage=Depends(get_media_storage),
) -> Response:
    return avatar_response(db, storage, _require_friend(db, session.account_id, friendship_id))


def _activity_target(
    kind: ProfileSource | None, source_id: UUID | None, viewer_id: UUID, db: Session,
) -> UUID:
    if kind is None and source_id is None:
        return viewer_id
    if kind is None or source_id is None:
        raise HTTPException(422, "El origen del perfil está incompleto.")
    if kind == "friend":
        return _require_friend(db, viewer_id, source_id)
    if kind == "person":
        return _require_directory_profile(db, viewer_id, source_id).account_id
    try:
        author, _ = visible_content_author(db, kind=kind, target_id=source_id, viewer_id=viewer_id, lock=False)
    except SocialRuleError:
        raise HTTPException(404, "Profile not found.") from None
    return author


@router.post("/report/{kind}/{source_id}", status_code=204)
def report_profile(kind: ProfileSource, source_id: UUID, data: ReportReasonDraft,
                   session: UserSession = Depends(require_csrf), db: Session = db_session):
    target_id = _activity_target(kind, source_id, session.account_id, db)
    try:
        report_visible_account(db, reporter_id=session.account_id, target_id=target_id, reason=data.reason, note=data.note)
    except ModerationError as error:
        raise HTTPException(error.status_code, str(error)) from None


@router.get("/activity/posts", response_model=FeedResponse)
def profile_posts(
    kind: ProfileSource | None = None, source_id: UUID | None = None,
    photos_only: bool = False, before: datetime | None = None, before_id: UUID | None = None,
    limit: int = Query(12, ge=1, le=30),
    session: UserSession = Depends(get_current_session), db: Session = db_session,
):
    viewer_id = session.account_id
    author = _activity_target(kind, source_id, viewer_id, db)
    if (before is None) != (before_id is None):
        raise HTTPException(422, "El cursor de publicaciones está incompleto.")
    rows = list_profile_posts(
        db, viewer_id=viewer_id, author_id=author, limit=limit + 1, photos_only=photos_only,
        before=before, before_id=before_id,
    )
    items = feed_items(db, rows[:limit], viewer_id)
    tail = items[-1] if len(rows) > limit else None
    return FeedResponse(items=items, next_before=tail.created_at if tail else None, next_before_id=tail.id if tail else None)


class ProfileCollectionPage(BaseModel):
    items: list[CollectionItem]
    next_offset: int | None


@router.get("/activity/collections", response_model=ProfileCollectionPage)
def profile_collections(
    kind: ProfileSource | None = None, source_id: UUID | None = None,
    offset: int = Query(0, ge=0, le=2_147_483_500), limit: int = Query(12, ge=1, le=30),
    session: UserSession = Depends(get_current_session), db: Session = db_session,
):
    author = _activity_target(kind, source_id, session.account_id, db)
    query = (public_collections(session.account_id).where(ScriptureCollection.account_id == author)
             .order_by(ScriptureCollection.name, ScriptureCollection.id).offset(offset).limit(limit + 1))
    items = list(db.scalars(query))
    return ProfileCollectionPage(items=items[:limit], next_offset=offset + limit if len(items) > limit else None)

class PeopleSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    term: str = Field(max_length=60)

    @field_validator("term")
    @classmethod
    def normalize_term(cls, value: str) -> str:
        term = " ".join(value.split())
        if len(term.removeprefix("@").strip()) < 2:
            raise ValueError("Escribí al menos dos caracteres.")
        return term


class PersonResult(BaseModel):
    id: UUID
    display_name: str | None
    username: str | None
    avatar_url: str | None


class PersonSuggestion(PersonResult):
    mutual_friends: bool
    related_community: bool


class PeoplePage(BaseModel):
    items: list[PersonResult]
    next_offset: int | None


def _person_result(profile: UserProfile, avatars: set[UUID]) -> PersonResult:
    return PersonResult(
        id=profile.id, display_name=profile.visible_name, username=profile.visible_username,
        avatar_url=_directory_avatar_url(profile.id) if profile.account_id in avatars else None,
    )


@router.get("/people/suggestions", response_model=list[PersonSuggestion])
def people_suggestions(
    limit: int = Query(6, ge=1, le=20), session: UserSession = Depends(get_current_session),
    db: Session = db_session,
):
    matches = suggested_people(db, session.account_id, limit)
    avatars = accounts_with_avatar(db, {profile.account_id for profile, _, _ in matches})
    return [
        PersonSuggestion(**_person_result(profile, avatars).model_dump(),
                         mutual_friends=bool(mutual), related_community=bool(related))
        for profile, mutual, related in matches
    ]


@router.post("/people/search", response_model=PeoplePage)
def people_search(
    criteria: PeopleSearch, offset: int = Query(0, ge=0, le=2_147_483_500), limit: int = Query(20, ge=1, le=30),
    session: UserSession = Depends(require_csrf), db: Session = db_session,
):
    if offset == 0:
        update_people_search_history(db, session.account_id, criteria.term)
    matches = search_people(db, session.account_id, criteria.term.removeprefix("@").strip(), offset, limit + 1)
    page = matches[:limit]
    avatars = accounts_with_avatar(db, {profile.account_id for profile in page})
    return PeoplePage(
        items=[_person_result(profile, avatars) for profile in page],
        next_offset=offset + limit if len(matches) > limit else None,
    )


def _directory_avatar_url(profile_id: UUID) -> str:
    return f"/api/v1/profile/from-directory/{profile_id}/avatar"


def _require_directory_profile(db: Session, viewer_id: UUID, profile_id: UUID) -> UserProfile:
    profile = db.scalar(directory_profiles(viewer_id).where(UserProfile.id == profile_id))
    if profile is None:
        raise HTTPException(404, "Profile not found.")
    return profile


@router.get("/from-directory/{profile_id}", response_model=CommunityProfileResponse)
def get_directory_profile(
    profile_id: UUID, session: UserSession = Depends(get_current_session), db: Session = db_session,
):
    profile = _require_directory_profile(db, session.account_id, profile_id)
    show_details = db.scalar(select(or_(are_friends(session.account_id, profile.account_id),
                                        share_community(session.account_id, profile.account_id))))
    avatar_url = _directory_avatar_url(profile_id) if get_profile_avatar(db, profile.account_id) else None
    return _display_profile(profile, avatar_url, show_details=bool(show_details))


@router.get("/from-directory/{profile_id}/avatar")
def get_directory_avatar(
    profile_id: UUID, session: UserSession = Depends(get_current_session), db: Session = db_session,
    storage=Depends(get_media_storage),
):
    profile = _require_directory_profile(db, session.account_id, profile_id)
    return avatar_response(db, storage, profile.account_id)

@router.get("/people/history", response_model=list[str])
def get_people_history(session: UserSession = Depends(get_current_session), db: Session = db_session):
    return people_search_history(db, session.account_id)


@router.delete("/people/history", status_code=204)
def clear_people_history(session: UserSession = Depends(require_csrf), db: Session = db_session):
    update_people_search_history(db, session.account_id, None)


class ProfileContact(BaseModel):
    friendship: Literal["unavailable", "none", "incoming", "outgoing", "accepted"]
    messaging: Literal["unavailable", "none", "incoming", "outgoing", "accepted"]
    conversation_id: UUID | None = None


def _profile_contact(db: Session, viewer_id: UUID, other_id: UUID) -> ProfileContact:
    if viewer_id == other_id:
        return ProfileContact(friendship="unavailable", messaging="unavailable")
    friendship = friendship_between(db, viewer_id, other_id)
    message = message_request_between(db, viewer_id, other_id)
    return ProfileContact(
        friendship="none" if friendship is None else "accepted" if friendship.accepted_at
        else "outgoing" if friendship.requester_id == viewer_id else "incoming",
        messaging=("none" if recipient_available(db, viewer_id, other_id) else "unavailable") if message is None
        else "accepted" if message.accepted_at else "outgoing" if message.sender_id == viewer_id else "incoming",
        conversation_id=message.id if message is not None and message.accepted_at else None,
    )


class ContactAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: ProfileSource
    source_id: UUID
    action: Literal["friendship", "accept_friendship", "message"]


@router.get("/contact", response_model=ProfileContact)
def get_profile_contact(
    kind: ProfileSource, source_id: UUID,
    session: UserSession = Depends(get_passive_session), db: Session = db_session,
):
    viewer = session.account_id
    return _profile_contact(db, viewer, _activity_target(kind, source_id, viewer, db))


@router.post("/contact", response_model=ProfileContact)
def send_profile_contact(
    data: ContactAction, session: UserSession = Depends(require_csrf), db: Session = db_session,
):
    viewer = session.account_id
    other = _activity_target(data.kind, data.source_id, viewer, db)
    try:
        if data.action == "message":
            request_contact_with(db, sender_id=viewer, other_id=other)
        elif data.action == "accept_friendship":
            friendship = friendship_between(db, viewer, other)
            if friendship is None or not accept_friendship(db, account_id=viewer, friendship_id=friendship.id):
                raise FriendshipRuleError("Esta solicitud no está disponible.")
        else:
            request_friendship_with(db, requester=viewer, other=other)
    except (FriendshipRuleError, SocialRuleError):
        raise HTTPException(404, "Esta solicitud no está disponible.") from None
    return _profile_contact(db, viewer, other)
