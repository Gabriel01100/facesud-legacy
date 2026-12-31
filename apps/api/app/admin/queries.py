from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import String, and_, case, cast, func, or_, select, union_all
from sqlalchemy.orm import Session

from app.admin.policy import AdminAccess
from app.core.config import settings
from app.models.admin import AdminAssignment, AdminAuditEvent
from app.models.comment import Comment
from app.models.community import CommunitySector, MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import Account, AccountStatus, UserSession
from app.models.media import MediaAsset
from app.models.moderation import ContentReport
from app.models.profile import UserProfile
from app.models.post import Post
from app.moderation.service import report_visibility


def account_rows(db: Session, access: AdminAccess, *, q="", status=None, verified=None, since=None, until=None,
                 offset=0, limit=25, account_id=None):
    seen = select(func.max(UserSession.last_seen_at)).where(UserSession.account_id == Account.id).scalar_subquery()
    statement = select(Account, UserProfile.display_name, UserProfile.username, seen, AdminAssignment.account_id).outerjoin(
        UserProfile, UserProfile.account_id == Account.id,
    ).outerjoin(AdminAssignment, AdminAssignment.account_id == Account.id)
    if account_id:
        statement = statement.where(Account.id == account_id)
    if q:
        term = q.removeprefix("@")
        identifying = [UserProfile.display_name.icontains(q, autoescape=True), UserProfile.username.icontains(term, autoescape=True)]
        if access.allows("accounts.email"):
            identifying.append(Account.email_normalized.icontains(q, autoescape=True))
        try:
            identifying.append(Account.id == UUID(q))
        except ValueError:
            pass
        statement = statement.where(or_(*identifying))
    if status:
        statement = statement.where(Account.status == status)
    if verified is not None:
        statement = statement.where((Account.status != AccountStatus.PENDING_EMAIL) == verified)
    if since:
        statement = statement.where(Account.created_at >= datetime.combine(since, time.min, UTC))
    if until:
        statement = statement.where(Account.created_at <= datetime.combine(until, time.max, UTC))
    rows = db.execute(statement.order_by(Account.created_at.desc(), Account.id.desc()).offset(offset).limit(limit)).all()
    return [{
        "id": account.id, "display_name": name, "username": username,
        "email": account.email_normalized if access.allows("accounts.email") else None,
        "status": account.status, "email_verified": account.status != AccountStatus.PENDING_EMAIL,
        "created_at": account.created_at, "last_seen_at": seen_at, "suspended_until": account.suspended_until,
        "posting_restricted": account.posting_restricted,
        "manageable": assignment_id is None and account.email_normalized not in settings.account_admins,
    } for account, name, username, seen_at, assignment_id in rows]


verification_state = case(
    (UnitMembership.status == MembershipStatus.PENDING, func.coalesce(UnitMembership.review_stage, "pending")),
    else_=UnitMembership.status,
)


def _id_match(column, term: str):
    try:
        return column == UUID(term)
    except ValueError:
        return cast(column, String).icontains(term, autoescape=True)


def verification_rows(db: Session, *, status=None, q="", offset=0, limit=25, request_id=None):
    statement = select(UnitMembership, OrganizationUnit.name, UserProfile.username, verification_state.label("state")).join(
        OrganizationUnit, OrganizationUnit.id == UnitMembership.unit_id,
    ).outerjoin(UserProfile, UserProfile.account_id == UnitMembership.account_id)
    if status:
        statement = statement.where(verification_state == status)
    if request_id:
        statement = statement.where(UnitMembership.id == request_id)
    if q:
        statement = statement.where(or_(
            OrganizationUnit.name.icontains(q, autoescape=True), UserProfile.username.icontains(q, autoescape=True),
            _id_match(UnitMembership.id, q),
        ))
    rows = db.execute(statement.order_by(UnitMembership.requested_at.desc(), UnitMembership.id.desc()).offset(offset).limit(limit))
    return [{
        "id": item.id, "unit_name": unit, "username": username, "state": state,
        "requested_at": item.requested_at, "reviewed_at": item.reviewed_at,
    } for item, unit, username, state in rows]


report_state = case(
    (ContentReport.decision == "dismiss", "dismissed"),
    (ContentReport.resolved_at.is_not(None), "resolved"),
    else_=func.coalesce(ContentReport.review_stage, "pending"),
)


def report_query(access: AdminAccess):
    return select(ContentReport).where(report_visibility(None, include_sensitive=access.allows("reports.sensitive")))


def report_rows(db: Session, access: AdminAccess, *, status=None, q="", offset=0, limit=25, account_id=None):
    statement = report_query(access)
    if status:
        statement = statement.where(report_state == status)
    if q:
        statement = statement.where(or_(
            _id_match(ContentReport.id, q), ContentReport.reason.icontains(q, autoescape=True),
        ))
    if account_id:
        statement = statement.where(or_(
            and_(ContentReport.target_kind == "account", ContentReport.target_id == account_id),
            and_(ContentReport.target_kind == "image", ContentReport.target_id.in_(
                select(MediaAsset.id).where(MediaAsset.owner_account_id == account_id),
            )),
            and_(ContentReport.target_kind == "post", ContentReport.target_id.in_(
                select(Post.id).where(Post.author_account_id == account_id),
            )),
            and_(ContentReport.target_kind == "comment", ContentReport.target_id.in_(
                select(Comment.id).where(Comment.author_account_id == account_id),
            )),
        ))
    return list(db.scalars(statement.order_by(
        case((ContentReport.priority == "sensitive", 0), (ContentReport.priority == "high", 1), else_=2),
        ContentReport.created_at.desc(), ContentReport.id.desc(),
    ).offset(offset).limit(limit)))


def report_item(item: ContentReport):
    state = ("dismissed" if item.decision == "dismiss" else "resolved") if item.resolved_at else item.review_stage or "pending"
    return {
        "id": item.id, "target_kind": item.target_kind, "reason": item.reason, "created_at": item.created_at,
        "state": state, "priority": item.priority or "normal", "assignee_id": item.assignee_id,
        "resolver_id": item.resolver_id, "resolved_at": item.resolved_at,
    }


def audit_rows(db: Session, *, resource=None, resource_id=None, actions=None, offset=0, limit=25):
    statement = select(AdminAuditEvent)
    if resource:
        statement = statement.where(AdminAuditEvent.resource == resource)
    if resource_id:
        statement = statement.where(AdminAuditEvent.resource_id == resource_id)
    if actions:
        statement = statement.where(AdminAuditEvent.action.in_(actions))
    rows = db.scalars(statement.order_by(AdminAuditEvent.created_at.desc(), AdminAuditEvent.id.desc()).offset(offset).limit(limit))
    return [{
        "id": row.id, "actor_id": row.actor_id, "action": row.action, "resource": row.resource,
        "resource_id": row.resource_id, "outcome": row.outcome, "reason": row.reason, "created_at": row.created_at,
    } for row in rows]


def role_rows(db: Session):
    return [{"id": grant.account_id, "role": grant.role, "username": username}
            for grant, username in db.execute(select(AdminAssignment, UserProfile.username).outerjoin(
                UserProfile, UserProfile.account_id == AdminAssignment.account_id,
            ).order_by(AdminAssignment.account_id).limit(100))]


def count(db, column, *conditions):
    return db.scalar(select(func.count()).select_from(column.class_).where(*conditions)) or 0


def overview(db: Session, access: AdminAccess, start: date, end: date):
    low, high = datetime.combine(start, time.min, UTC), datetime.combine(end, time.max, UTC)
    report_scope = report_visibility(None, include_sensitive=access.allows("reports.sensitive"))
    online = select(UserSession.account_id, func.max(UserSession.last_seen_at).label("seen")).where(
        UserSession.last_seen_at.is_not(None),
    ).group_by(UserSession.account_id).subquery()
    activity_day = func.date(online.c.seen)
    activity = db.execute(select(activity_day, func.count()).where(online.c.seen.between(low, high)).group_by(activity_day))
    plotted = {"activity": {str(day): value for day, value in activity}}
    metrics = {
        "accounts": count(db, Account.id),
        "active_accounts": count(db, Account.id, Account.status == AccountStatus.ACTIVE),
        "new_accounts": count(db, Account.id, Account.created_at.between(low, high)),
        "verification_pending": count(db, UnitMembership.id, UnitMembership.status == MembershipStatus.PENDING),
        "posts": count(db, Post.id, Post.created_at.between(low, high)),
        "groups": count(db, CommunitySector.id, CommunitySector.unit_id.in_(
            select(OrganizationUnit.id).where(OrganizationUnit.status == UnitStatus.ACTIVE),
        )),
        "reports_pending": count(db, ContentReport.id, ContentReport.resolved_at.is_(None), report_scope),
    }
    for key, column, extra in (
        ("registrations", Account.created_at, ()), ("posts", Post.created_at, ()),
        ("reports_opened", ContentReport.created_at, (report_scope,)),
        ("reports_resolved", ContentReport.resolved_at, (report_scope,)),
    ):
        day = func.date(column)
        plotted[key] = {str(day_): value for day_, value in db.execute(
            select(day, func.count()).where(column.between(low, high), *extra).group_by(day)
        )}
    series = []
    for offset in range((end - start).days + 1):
        day = (start + timedelta(days=offset)).isoformat()
        series.append({"day": day, **{key: plot.get(day, 0) for key, plot in plotted.items()}})
    recent = union_all(
        select(Account.created_at.label("at"), cast(Account.id, String).label("id"), cast("registration", String(40)).label("kind")),
        select(UnitMembership.requested_at, cast(UnitMembership.id, String), cast("verification", String(40)))
            .where(UnitMembership.reviewer_account_id.is_not(None) | (UnitMembership.status == MembershipStatus.PENDING)),
        select(ContentReport.created_at, cast(ContentReport.id, String), cast("report_opened", String(40))).where(report_scope),
        select(ContentReport.resolved_at, cast(ContentReport.id, String), cast("report_resolved", String(40)))
            .where(ContentReport.resolved_at.is_not(None), report_scope),
        select(AdminAuditEvent.created_at, cast(AdminAuditEvent.id, String), AdminAuditEvent.action).where(
            AdminAuditEvent.action.in_(("suspend", "disable", "reactivate", "role_changed")),
        ),
    ).subquery()
    activity = db.execute(
        select(recent.c.at, recent.c.kind).order_by(recent.c.at.desc(), recent.c.id).limit(12)
    ).mappings() if access.allows("accounts.manage") else ()
    return {
        "metrics": metrics, "series": series,
        "recent": [dict(row) for row in activity],
    }
