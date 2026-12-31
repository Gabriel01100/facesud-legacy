from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.community import can_review, require_reviewer
from app.api.dependencies.identity import get_current_session, require_csrf, require_csrf_without_touch
from app.api.schemas.community import (
    DirectoryMember, SectorDraft, SectorItem, UnitDetails, MembershipReply, MembershipRequestCreate, MembershipResponse, MembershipReviewRequest,
    ReviewQueueItem, UnitCreateRequest, UnitCreatedResponse, UnitResponse,
)
from app.community.access import has_unit_access
from app.community.service import (
    CommunityRuleError, DuplicateUnitName, create_unit, get_own_memberships, list_active_units,
    edit_unit, leave_unit, normalized_name_key, list_review_requests, post_notifications_enabled, request_membership,
    review_membership, set_post_notifications,
)
from app.community.suggestions import suggested_units
from app.core.database import db_session
from app.identity.sessions import touch_session
from app.models.community import CommunitySector, MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import Account, AccountStatus, UserSession
from app.models.profile import UserProfile
from app.safety.policy import accounts_can_interact

router = APIRouter(prefix="/api/v1/community", tags=["community"])


def _unit(unit: OrganizationUnit) -> UnitResponse:
    return UnitResponse(
        id=unit.id, parent_id=unit.parent_id, unit_type=unit.unit_type, name=unit.name,
        country_code=unit.country_code, administrative_area=unit.administrative_area, locality=unit.locality,
    )


def _membership(request: UnitMembership, unit: OrganizationUnit) -> MembershipResponse:
    return MembershipResponse(
        id=request.id, unit=_unit(unit), status=request.status, requested_at=request.requested_at,
        reviewed_at=request.reviewed_at, provisional=True,
        review_stage=request.review_stage, follow_up=request.follow_up,
    )


@router.get("/access")
def get_access(session: UserSession = Depends(get_current_session), db: Session = db_session) -> dict[str, bool]:
    return {"can_review": can_review(session, db)}


@router.get("/units/me", response_model=list[UnitResponse])
def get_my_units(session: UserSession = Depends(get_current_session), db: Session = db_session):
    units = db.scalars(
        select(OrganizationUnit)
        .where(has_unit_access(session.account_id, OrganizationUnit.id))
        .order_by(OrganizationUnit.unit_type, OrganizationUnit.name)
    )
    return [_unit(unit) for unit in units]


@router.get("/units", response_model=list[UnitResponse])
def get_units(db: Session = db_session):
    return [_unit(unit) for unit in list_active_units(db)]


@router.get("/units/suggested", response_model=list[UnitResponse])
def get_suggested_units(session: UserSession = Depends(get_current_session), db: Session = db_session):
    return [_unit(unit) for unit in suggested_units(db, session.account_id)]


@router.post("/units", response_model=UnitCreatedResponse, status_code=status.HTTP_201_CREATED)
def add_unit(
    data: UnitCreateRequest,
    session: UserSession = Depends(require_csrf),
    db: Session = db_session,
):
    require_reviewer(session, db)
    try:
        unit, joined = create_unit(
            db, creator_id=session.account_id, name=data.name, unit_type=data.unit_type, country_code=data.country_code,
            parent_id=data.parent_id, administrative_area=data.administrative_area, locality=data.locality,
        )
        db.commit()
        return UnitCreatedResponse(**_unit(unit).model_dump(), joined=joined)
    except DuplicateUnitName as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except CommunityRuleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.post("/membership-requests", response_model=MembershipResponse, status_code=status.HTTP_201_CREATED)
def create_membership_request(
    data: MembershipRequestCreate,
    session: UserSession = Depends(require_csrf),
    db: Session = db_session,
):
    try:
        request = request_membership(db, session.account_id, data.unit_id)
        unit = db.get(OrganizationUnit, request.unit_id)
        return _membership(request, unit)
    except CommunityRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.post("/membership-requests/{request_id}/reply", status_code=204)
def reply_to_membership(request_id: UUID, data: MembershipReply, session: UserSession = Depends(require_csrf),
                        db: Session = db_session):
    record = db.scalar(select(UnitMembership).where(
        UnitMembership.id == request_id, UnitMembership.account_id == session.account_id,
    ).with_for_update())
    if record is None:
        raise HTTPException(404, "Solicitud no disponible.")
    if record.status != MembershipStatus.PENDING or record.review_stage != "needs_info":
        raise HTTPException(409, "La solicitud no espera información adicional.")
    record.follow_up_reply = data.message
    record.review_stage = "in_review"


@router.get("/membership/me", response_model=list[MembershipResponse])
def my_memberships(session: UserSession = Depends(get_current_session), db: Session = db_session):
    return [_membership(request, unit) for request, unit in get_own_memberships(db, session.account_id)]


@router.get("/review/requests", response_model=list[ReviewQueueItem])
def review_queue(session: UserSession = Depends(get_current_session), db: Session = db_session):
    require_reviewer(session, db)
    return [
        ReviewQueueItem(
            id=request.id, unit=_unit(unit), status=request.status,
            requested_at=request.requested_at, account_reference=account.email_normalized,
        )
        for request, unit, account in list_review_requests(db)
    ]


@router.post("/review/requests/{request_id}", response_model=MembershipResponse)
def decide_request(
    request_id: str,
    data: MembershipReviewRequest,
    session: UserSession = Depends(require_csrf),
    db: Session = db_session,
):
    require_reviewer(session, db)
    import uuid
    try:
        parsed_id = uuid.UUID(request_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Request not found.") from None
    try:
        request = review_membership(
            db, request_id=parsed_id, reviewer_id=session.account_id, decision=data.decision, note=data.note,
        )
        unit = db.get(OrganizationUnit, request.unit_id)
        return _membership(request, unit)
    except CommunityRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None

def _active_unit(db: Session, unit_id: UUID, *, lock=False):
    query = select(OrganizationUnit).where(OrganizationUnit.id == unit_id, OrganizationUnit.status == UnitStatus.ACTIVE)
    unit = db.scalar(query.with_for_update() if lock else query)
    if unit is None:
        raise HTTPException(404, "Comunidad no disponible.")
    return unit


@router.put("/units/{unit_id}", response_model=UnitResponse)
def update_unit(unit_id: UUID, data: UnitDetails, session: UserSession = Depends(require_csrf),
                db: Session = db_session):
    require_reviewer(session, db)
    unit = _active_unit(db, unit_id, lock=True)
    try:
        return _unit(edit_unit(db, unit, **data.model_dump()))
    except DuplicateUnitName as error:
        raise HTTPException(409, str(error)) from None


class CommunityPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    notify_posts: bool


@router.get("/units/{unit_id}/preferences", response_model=CommunityPreferences)
def get_community_preferences(unit_id: UUID, session: UserSession = Depends(get_current_session), db: Session = db_session):
    try:
        return CommunityPreferences(notify_posts=post_notifications_enabled(db, session.account_id, unit_id))
    except CommunityRuleError as exc:
        raise HTTPException(404, str(exc)) from None


@router.put("/units/{unit_id}/preferences", response_model=CommunityPreferences)
def update_community_preferences(unit_id: UUID, data: CommunityPreferences,
                                 session: UserSession = Depends(require_csrf_without_touch), db: Session = db_session):
    try:
        set_post_notifications(db, session.account_id, unit_id, data.notify_posts)
        touch_session(db, session)
    except CommunityRuleError as exc:
        raise HTTPException(404, str(exc)) from None
    return data


@router.delete("/units/{unit_id}/membership", status_code=204)
def leave_community(unit_id: UUID, session: UserSession = Depends(require_csrf_without_touch), db: Session = db_session):
    try:
        leave_unit(db, session.account_id, unit_id)
        touch_session(db, session)
    except CommunityRuleError as exc:
        raise HTTPException(404, str(exc)) from None


@router.get("/units/{unit_id}/members", response_model=list[DirectoryMember])
def members(unit_id: UUID, offset: int = Query(0, ge=0, le=2_147_483_500), limit: int = Query(25, ge=1, le=50),
            session: UserSession = Depends(get_current_session), db: Session = db_session):
    _active_unit(db, unit_id)
    rows = db.execute(select(UserProfile.visible_name, UserProfile.visible_username).select_from(Account)
        .outerjoin(UserProfile, UserProfile.account_id == Account.id)
        .where(Account.status == AccountStatus.ACTIVE, has_unit_access(Account.id, unit_id),
               accounts_can_interact(session.account_id, Account.id))
        .order_by(UserProfile.visible_name, UserProfile.visible_username, Account.id).offset(offset).limit(limit))
    return [DirectoryMember(display_name=name, username=username) for name, username in rows]


@router.get("/units/{unit_id}/sectors", response_model=list[SectorItem])
def list_sectors(unit_id: UUID, session: UserSession = Depends(get_current_session), db: Session = db_session):
    if not db.scalar(select(has_unit_access(session.account_id, unit_id))):
        raise HTTPException(404, "Comunidad no disponible.")
    return list(db.scalars(select(CommunitySector).where(CommunitySector.unit_id == unit_id)
                           .order_by(CommunitySector.name, CommunitySector.id)))


@router.post("/units/{unit_id}/sectors", response_model=SectorItem, status_code=201)
def create_sector(unit_id: UUID, data: SectorDraft, session: UserSession = Depends(require_csrf),
                  db: Session = db_session):
    require_reviewer(session, db)
    if not db.scalar(select(has_unit_access(session.account_id, unit_id))):
        raise HTTPException(404, "Comunidad no disponible.")
    key = normalized_name_key(data.name)
    if key == "comunidad general":
        raise HTTPException(422, "El nombre Comunidad general está reservado.")
    sector = CommunitySector(unit_id=unit_id, name_key=key, **data.model_dump())
    try:
        with db.begin_nested():
            db.add(sector)
            db.flush()
    except IntegrityError:
        if db.scalar(select(CommunitySector.id).where(
            CommunitySector.unit_id == unit_id, CommunitySector.name_key == sector.name_key,
        )) is not None:
            raise HTTPException(409, "Ya existe un sector con ese nombre en esta comunidad.") from None
        raise
    return sector
