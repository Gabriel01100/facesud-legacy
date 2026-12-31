import unicodedata
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.admin.audit import record_event
from app.community.access import has_unit_access
from app.core.config import settings
from app.models.community import CommunityPostPreference, MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import Account, AccountStatus
from app.models.request_notification import RequestNoticeKind, RequestNotification


class CommunityRuleError(Exception):
    pass


class DuplicateUnitName(CommunityRuleError):
    pass


def list_active_units(db: Session) -> list[OrganizationUnit]:
    return list(db.scalars(
        select(OrganizationUnit).where(OrganizationUnit.status == UnitStatus.ACTIVE)
        .order_by(OrganizationUnit.country_code, OrganizationUnit.name)
    ))


def normalized_name_key(name: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def create_unit(
    db: Session, *, creator_id: uuid.UUID, name: str, unit_type, country_code: str,
    parent_id, administrative_area, locality,
) -> tuple[OrganizationUnit, bool]:
    _lock_active_account(db, creator_id)
    if parent_id is not None:
        parent = db.scalar(select(OrganizationUnit).where(OrganizationUnit.id == parent_id).with_for_update())
        if parent is None or parent.status != UnitStatus.ACTIVE:
            raise CommunityRuleError("Parent unit does not exist or is inactive.")
        allowed_parent = {"branch": {"stake", "ward"}, "ward": {"stake"}, "stake": set()}
        if parent.unit_type.value not in allowed_parent[unit_type.value]:
            raise CommunityRuleError("Invalid parent unit type.")
        if parent.country_code != country_code:
            raise CommunityRuleError("Parent and child units must belong to the same country.")
    name_key = normalized_name_key(name)
    unit = OrganizationUnit(
        name=name, name_key=name_key, unit_type=unit_type, country_code=country_code, parent_id=parent_id,
        administrative_area=administrative_area, locality=locality, status=UnitStatus.ACTIVE,
    )
    try:
        with db.begin_nested():
            db.add(unit)
            db.flush()
    except IntegrityError:
        if db.scalar(select(OrganizationUnit.id).where(
            OrganizationUnit.unit_type == unit_type, OrganizationUnit.name_key == name_key
        )) is not None:
            raise DuplicateUnitName("Ya existe una unidad de este tipo con ese nombre.") from None
        raise
    db.add(UnitMembership(
        account_id=creator_id, unit_id=unit.id, status=MembershipStatus.APPROVED,
        reviewed_at=datetime.now(timezone.utc), review_note="Provisional membership granted on unit creation.",
    ))
    db.flush()
    return unit, True


def _lock_active_account(db: Session, account_id: uuid.UUID) -> None:
    account = db.scalar(select(Account).where(Account.id == account_id).with_for_update())
    if account is None or account.status != AccountStatus.ACTIVE:
        raise CommunityRuleError("An active account is required.")


def request_membership(db: Session, account_id: uuid.UUID, unit_id: uuid.UUID) -> UnitMembership:
    _lock_active_account(db, account_id)
    unit = db.scalar(select(OrganizationUnit).where(
        OrganizationUnit.id == unit_id, OrganizationUnit.status == UnitStatus.ACTIVE
    ))
    if unit is None:
        raise CommunityRuleError("Unit not found or inactive.")
    existing_pending = db.scalar(select(UnitMembership).where(
        UnitMembership.account_id == account_id, UnitMembership.unit_id == unit_id,
        UnitMembership.status == MembershipStatus.PENDING,
    ))
    if existing_pending:
        raise CommunityRuleError("A request for this community already exists.")
    approved = db.scalar(select(UnitMembership).where(
        UnitMembership.account_id == account_id, UnitMembership.unit_id == unit_id,
        UnitMembership.status == MembershipStatus.APPROVED,
    ))
    if approved:
        raise CommunityRuleError("An approved link to this community already exists.")
    request = UnitMembership(account_id=account_id, unit_id=unit_id, status=MembershipStatus.PENDING)
    db.add(request)
    db.flush()
    reviewers = db.scalars(select(Account.id).where(
        Account.email_normalized.in_(settings.community_reviewers),
        Account.status == AccountStatus.ACTIVE,
        Account.id != account_id,
    ))
    db.add_all([
        RequestNotification(recipient_id=reviewer_id, kind=RequestNoticeKind.COMMUNITY_REQUEST, membership_id=request.id)
        for reviewer_id in reviewers
    ])
    return request


def post_notifications_enabled(db: Session, account_id: uuid.UUID, unit_id: uuid.UUID) -> bool:
    if not db.scalar(select(has_unit_access(account_id, unit_id))):
        raise CommunityRuleError("Comunidad no disponible.")
    return db.get(CommunityPostPreference, (unit_id, account_id)) is not None


def set_post_notifications(db: Session, account_id: uuid.UUID, unit_id: uuid.UUID, enabled: bool) -> None:
    _lock_active_account(db, account_id)
    current = post_notifications_enabled(db, account_id, unit_id)
    if enabled and not current:
        db.add(CommunityPostPreference(unit_id=unit_id, account_id=account_id, enabled_at=datetime.now(timezone.utc)))
    if current and not enabled:
        db.execute(delete(CommunityPostPreference).filter_by(unit_id=unit_id, account_id=account_id))


def leave_unit(db: Session, account_id: uuid.UUID, unit_id: uuid.UUID) -> None:
    _lock_active_account(db, account_id)
    membership = db.scalar(select(UnitMembership).where(
        UnitMembership.account_id == account_id, UnitMembership.unit_id == unit_id,
        UnitMembership.status == MembershipStatus.APPROVED,
    ).with_for_update())
    if membership is None:
        raise CommunityRuleError("No tenés una vinculación directa para dejar esta comunidad.")
    membership.status = MembershipStatus.REVOKED
    db.flush()
    db.execute(delete(CommunityPostPreference).where(
        CommunityPostPreference.account_id == account_id,
        or_(CommunityPostPreference.unit_id == unit_id,
            ~has_unit_access(account_id, CommunityPostPreference.unit_id)),
    ))


def get_own_memberships(db: Session, account_id: uuid.UUID) -> list[tuple[UnitMembership, OrganizationUnit]]:
    rows = db.execute(
        select(UnitMembership, OrganizationUnit)
        .join(OrganizationUnit, OrganizationUnit.id == UnitMembership.unit_id)
        .where(UnitMembership.account_id == account_id)
        .order_by(UnitMembership.requested_at.desc())
    )
    return list(rows)


def list_review_requests(db: Session) -> list[tuple[UnitMembership, OrganizationUnit, Account]]:
    rows = db.execute(
        select(UnitMembership, OrganizationUnit, Account)
        .join(OrganizationUnit, OrganizationUnit.id == UnitMembership.unit_id)
        .join(Account, Account.id == UnitMembership.account_id)
        .where(UnitMembership.status == MembershipStatus.PENDING)
        .order_by(UnitMembership.requested_at.asc())
        .limit(100)
    )
    return list(rows)


def review_membership(
    db: Session, *, request_id: uuid.UUID, reviewer_id: uuid.UUID, decision: MembershipStatus, note: str | None
) -> UnitMembership:
    account_id = db.scalar(
        select(UnitMembership.account_id).where(
            UnitMembership.id == request_id, UnitMembership.status == MembershipStatus.PENDING
        )
    )
    if account_id is None:
        raise CommunityRuleError("Pending request not found.")
    if account_id == reviewer_id:
        raise CommunityRuleError("Reviewers cannot decide their own membership request.")
    _lock_active_account(db, account_id)
    request = db.scalar(select(UnitMembership).where(UnitMembership.id == request_id).with_for_update())
    if request is None or request.status != MembershipStatus.PENDING:
        raise CommunityRuleError("Pending request not found.")
    unit = db.get(OrganizationUnit, request.unit_id)
    if unit is None or unit.status != UnitStatus.ACTIVE:
        raise CommunityRuleError("La comunidad ya no está activa.")
    if decision == MembershipStatus.APPROVED:
        approved = db.scalar(select(UnitMembership).where(
            UnitMembership.account_id == request.account_id, UnitMembership.unit_id == request.unit_id,
            UnitMembership.status == MembershipStatus.APPROVED,
        ))
        if approved:
            raise CommunityRuleError("This account already has an approved community link.")
    request.status = decision
    request.review_stage = None
    request.follow_up = None
    request.follow_up_reply = None
    request.reviewed_at = datetime.now(timezone.utc)
    request.reviewer_account_id = reviewer_id
    request.review_note = note.strip() if note and note.strip() else None
    record_event(db, reviewer_id, f"verification_{decision.value}", "verification", request.id,
                 reason=request.review_note)
    decision_kind = (RequestNoticeKind.COMMUNITY_ACCEPTED if decision == MembershipStatus.APPROVED
                     else RequestNoticeKind.COMMUNITY_REJECTED)
    db.add(RequestNotification(recipient_id=request.account_id, kind=decision_kind, membership_id=request.id))
    db.flush()
    return request


def edit_unit(db: Session, unit: OrganizationUnit, *, name: str,
              administrative_area: str | None, locality: str | None) -> OrganizationUnit:
    key = normalized_name_key(name)
    try:
        with db.begin_nested():
            unit.name = name
            unit.name_key = key
            unit.administrative_area = administrative_area
            unit.locality = locality
            db.flush()
    except IntegrityError:
        if db.scalar(select(OrganizationUnit.id).where(
            OrganizationUnit.id != unit.id, OrganizationUnit.unit_type == unit.unit_type,
            OrganizationUnit.name_key == key,
        )) is not None:
            raise DuplicateUnitName("Ya existe una unidad de este tipo con ese nombre.") from None
        raise
    return unit
