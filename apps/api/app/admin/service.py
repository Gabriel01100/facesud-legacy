from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.admin.audit import record_event
from app.admin.policy import AdminAccess, resolve_access
from app.admin.queries import report_query
from app.admin.schemas import AccountAction, ChangeRole, ReportAction, VerificationAction
from app.community.service import review_membership
from app.core.config import settings
from app.identity.account_management import lock_account, suspend_account
from app.models.request_notification import RequestNoticeKind, RequestNotification
from app.models.admin import AdminAssignment
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import Account, AccountStatus, UserSession
from app.models.moderation import ContentReport
from app.moderation.service import resolve_report


class AdminRuleError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


WRITE_WINDOW = timedelta(minutes=15)


def fresh_auth(instant: datetime | None) -> bool:
    if instant is None:
        return False
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    return datetime.now(UTC) - instant < WRITE_WINDOW


def change_role(db: Session, actor_id: UUID, target_id: UUID, draft: ChangeRole):
    if actor_id == target_id:
        raise AdminRuleError(403, "No podés modificar tus propios permisos.")
    target = lock_account(db, target_id)
    if target is None:
        raise AdminRuleError(404, "Cuenta no disponible.")
    if target.email_normalized in settings.account_admins:
        raise AdminRuleError(403, "La administración inicial se configura en el servidor.")
    if draft.role is not None and target.status != AccountStatus.ACTIVE:
        raise AdminRuleError(409, "La cuenta debe tener el correo confirmado y estar activa.")
    assignment = db.get(AdminAssignment, target_id)
    previous_role = assignment.role if assignment else None
    if previous_role == draft.role:
        return
    if draft.role is None:
        db.delete(assignment)
    elif assignment is None:
        db.add(AdminAssignment(account_id=target_id, role=draft.role))
    else:
        assignment.role = draft.role
    db.execute(update(UserSession).where(UserSession.account_id == target_id).values(admin_opened_at=None))
    record_event(db, actor_id, "role_changed", "account", target_id,
                 reason=f"{previous_role or 'sin rol'} → {draft.role or 'sin rol'}. {draft.reason}"[:500])


def manage_account(db: Session, actor_id: UUID, target_id: UUID, draft: AccountAction):
    target = lock_account(db, target_id)
    if target is None:
        raise AdminRuleError(404, "Cuenta no disponible.")
    if target_id == actor_id or target.email_normalized in settings.account_admins or db.get(AdminAssignment, target_id):
        raise AdminRuleError(403, "Revocá primero la asignación del equipo interno.")
    if draft.until is not None and (draft.action != "suspend" or draft.until <= datetime.now(UTC)):
        raise AdminRuleError(422, "La suspensión temporal requiere una fecha futura.")
    if draft.action in ("suspend", "disable"):
        if target.status not in (AccountStatus.ACTIVE, AccountStatus.SUSPENDED):
            raise AdminRuleError(409, "La cuenta no permite esta acción.")
        suspend_account(db, target, until=draft.until, disable=draft.action == "disable")
    elif draft.action == "reactivate":
        if target.status not in (AccountStatus.SUSPENDED, AccountStatus.DISABLED):
            raise AdminRuleError(409, "La cuenta no está suspendida ni desactivada.")
        target.status = AccountStatus.ACTIVE
        target.suspended_until = None
    elif draft.action in ("restrict_posting", "restore_posting"):
        target.posting_restricted = draft.action == "restrict_posting"
    record_event(db, actor_id, draft.action, "account", target_id, reason=draft.reason)
    return target


def decide_verification(db: Session, actor_id: UUID, request_id: UUID, draft: VerificationAction):
    if draft.action in ("approve", "reject"):
        review_membership(
            db, request_id=request_id, reviewer_id=actor_id,
            decision=MembershipStatus.APPROVED if draft.action == "approve" else MembershipStatus.REJECTED,
            note=draft.reason,
        )
        return
    record = db.scalar(select(UnitMembership).where(UnitMembership.id == request_id).with_for_update())
    if record is None:
        raise AdminRuleError(404, "Solicitud no disponible.")
    if record.account_id == actor_id:
        raise AdminRuleError(403, "No podés revisar tu propia vinculación.")
    if draft.action != "note":
        unit = db.get(OrganizationUnit, record.unit_id)
        if record.status != MembershipStatus.PENDING or unit is None or unit.status != UnitStatus.ACTIVE:
            raise AdminRuleError(409, "La solicitud ya no está pendiente en una comunidad activa.")
        new_follow_up = record.review_stage != "needs_info" or record.follow_up != draft.reason
        record.review_stage = draft.action
        if draft.action == "needs_info":
            if new_follow_up:
                db.add(RequestNotification(recipient_id=record.account_id, kind=RequestNoticeKind.COMMUNITY_NEEDS_INFO,
                                           membership_id=record.id))
            record.follow_up = draft.reason
            record.follow_up_reply = None
    record_event(db, actor_id, f"verification_{draft.action}", "verification", request_id,
                 reason=draft.reason)


def moderate(db: Session, actor_id: UUID, access: AdminAccess, report_id: UUID, draft: ReportAction):
    if draft.assignee_id is not None and draft.action != "assign":
        raise AdminRuleError(422, "Elegí la acción de asignación.")
    if draft.action in ("hide", "dismiss"):
        resolve_report(db, unit_ids=None, report_id=report_id, resolver_id=actor_id, decision=draft.action,
                       note=draft.reason, include_sensitive=access.allows("reports.sensitive"))
        return
    report = db.scalar(report_query(access).where(ContentReport.id == report_id).with_for_update())
    if report is None:
        raise AdminRuleError(404, "Reporte no disponible.")
    if report.resolved_at is not None:
        raise AdminRuleError(409, "El reporte ya fue cerrado.")
    if draft.action == "claim":
        if report.assignee_id is not None and report.assignee_id != actor_id and not access.allows("reports.sensitive"):
            raise AdminRuleError(409, "El reporte ya tiene responsable.")
        report.assignee_id = actor_id
        report.review_stage = "in_review"
    elif draft.action == "assign":
        if not access.allows("reports.sensitive"):
            raise AdminRuleError(403, "Solo un administrador puede asignar el caso a otra cuenta.")
        assignee = resolve_access(db, db.get(Account, draft.assignee_id)) if draft.assignee_id else AdminAccess()
        if not assignee.allows("reports") or (report.priority == "sensitive" and not assignee.allows("reports.sensitive")):
            raise AdminRuleError(422, "El responsable debe tener permiso para este caso.")
        report.assignee_id = draft.assignee_id
        report.review_stage = "in_review"
    elif draft.action in ("escalate", "escalate_sensitive"):
        if draft.action == "escalate_sensitive":
            report.priority = "sensitive"
        elif report.priority != "sensitive":
            report.priority = "high"
        report.assignee_id = None
    else:
        report.review_stage = draft.action
    record_event(db, actor_id, f"report_{draft.action}", "report", report_id, reason=draft.reason)
