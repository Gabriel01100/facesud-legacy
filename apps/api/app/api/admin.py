from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.admin import queries, service
from app.admin.audit import record_event
from app.admin.policy import ROLE_PERMISSIONS, AdminAccess, resolve_access
from app.admin.schemas import (
    AccountAction, AccountFilters, AuditItem, ChangeRole, EnterPanel, ReportAction, ReportState, ScheduleDaily, SearchDraft,
    VerificationAction, VerificationState,
)
from app.api.dependencies.identity import get_current_session, identity_client_address, require_csrf_without_touch
from app.community.service import CommunityRuleError
from app.core.cache import check_redis
from app.core.config import settings
from app.core.database import check_database, get_db
from app.api.schemas.scripture import ScriptureItem
from app.identity.account_management import erase_account, lock_account, validate_current_password
from app.identity.rate_limit import consume_admin_attempt, consume_password_change_attempt
from app.media.account_cleanup import purge_after_account_deletion
from app.media.service import MediaRuleError, read_image_for_review
from app.media.storage import MediaStorage, MediaStorageError, get_media_storage
from app.models.comment import Comment
from app.models.community import CommunitySector, MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import Account, AccountStatus, UserSession
from app.models.media import MediaAsset
from app.models.moderation import ContentReport
from app.models.post import Post
from app.models.scripture import DailyScripture, ScriptureReference
from app.moderation.service import ModerationError, pending_report_post, review_report_content
from app.spiritual.service import set_daily_reference


class AdminRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def private_handler(request):
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, "Revisá los datos ingresados.") from None
            except service.AdminRuleError as error:
                raise HTTPException(error.status, str(error)) from None
            except CommunityRuleError as error:
                raise HTTPException(409, str(error)) from None
            except ModerationError as error:
                raise HTTPException(error.status_code, str(error)) from None

        return private_handler


router = APIRouter(prefix="/api/v1/admin", tags=["internal administration"], route_class=AdminRoute)
OFFSET = Query(0, ge=0, le=100_000)
LIMIT = Query(25, ge=1, le=50)
TERM = Query("", max_length=320)


def _require(db: Session, session: UserSession, permission: str | None = None, *, write=False) -> AdminAccess:
    account = lock_account(db, session.account_id) if write else session.account
    access = resolve_access(db, account)
    if not access.permissions or (permission is not None and not access.allows(permission)):
        raise HTTPException(403, "No tenés permiso para esta operación.")
    if write and not service.fresh_auth(session.admin_opened_at):
        raise HTTPException(403, "Volvé a confirmar tu contraseña en el panel.")
    return access


def _limited_request(request: Request, session: UserSession = Depends(require_csrf_without_touch),
                     db: Session = Depends(get_db)) -> UserSession:
    _require(db, session)
    retry = consume_admin_attempt(db, ip_address=identity_client_address(request),
                                  email=session.account.email_normalized, search=request.url.path.endswith("/search"))
    db.commit()
    if retry is not None:
        raise HTTPException(429, "Demasiadas solicitudes. Probá más tarde.", headers={"Retry-After": str(retry)})
    return session


def _term(q: str) -> str:
    return q.strip().replace("\x00", "")


def _page(items, limit, offset):
    return {"items": items[:limit], "next_offset": offset + limit if len(items) > limit else None}


@router.get("/access")
def access(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    info = resolve_access(db, session.account)
    return {"role": info.role, "permissions": sorted(info.permissions), "write_ready": service.fresh_auth(session.admin_opened_at)}


@router.post("/session", status_code=204)
def enter(data: EnterPanel, request: Request, session: UserSession = Depends(require_csrf_without_touch),
          db: Session = Depends(get_db)):
    _require(db, session)
    retry = consume_password_change_attempt(db, ip_address=identity_client_address(request), email=session.account.email_normalized)
    db.commit()
    if retry is not None:
        raise HTTPException(429, "Demasiados intentos. Probá más tarde.", headers={"Retry-After": str(retry)})
    if not validate_current_password(db, session.account_id, data.password.get_secret_value()):
        record_event(db, session.account_id, "panel_reauthentication", "panel", outcome="denied")
        db.commit()
        raise HTTPException(403, "La contraseña actual es incorrecta.")
    active_session = db.scalar(select(UserSession).where(UserSession.id == session.id).with_for_update().execution_options(
        populate_existing=True,
    ))
    if active_session is None or active_session.revoked_at is not None:
        raise HTTPException(401, "La sesión ya no está disponible.")
    _require(db, active_session)
    record_event(db, session.account_id, "panel_reauthentication" if active_session.admin_opened_at else "panel_enter", "panel")
    active_session.admin_opened_at = datetime.now(UTC)


@router.delete("/session", status_code=204)
def leave(session: UserSession = Depends(require_csrf_without_touch), db: Session = Depends(get_db)):
    if session.admin_opened_at is not None:
        record_event(db, session.account_id, "panel_exit", "panel")
        session.admin_opened_at = None


@router.get("/overview")
def overview(days: int | None = None, start: date | None = None, end: date | None = None,
             session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    info = _require(db, session, "metrics")
    if days not in (None, 7, 30, 90) or (start is None) != (end is None) or (start is not None and days is not None):
        raise HTTPException(422, "Elegí un período válido.")
    end = end or datetime.now(UTC).date()
    start = start or end - timedelta(days=(days or 30) - 1)
    if not 0 <= (end - start).days < 366:
        raise HTTPException(422, "Elegí como máximo 366 días.")
    return queries.overview(db, info, start, end)


@router.post("/accounts/search")
def accounts(filters: AccountFilters, offset: int = OFFSET, limit: int = LIMIT,
             session: UserSession = Depends(_limited_request), db: Session = Depends(get_db)):
    info = _require(db, session, "accounts")
    if filters.since and filters.until and filters.since > filters.until:
        raise HTTPException(422, "Revisá el rango de registro.")
    return _page(queries.account_rows(db, info, **filters.model_dump(), offset=offset, limit=limit + 1), limit, offset)


@router.get("/accounts/{account_id}")
def account(account_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    info = _require(db, session, "accounts")
    rows = queries.account_rows(db, info, account_id=account_id)
    if not rows:
        raise HTTPException(404, "Cuenta no disponible.")
    result = {"account": rows[0]}
    if info.allows("accounts.manage") or info.allows("accounts.discipline"):
        result["history"] = queries.audit_rows(
            db, resource="account", resource_id=account_id,
            actions=("suspend", "reactivate", "disable", "restrict_posting", "restore_posting", "warn", "suspension_expired"),
        )
    if info.allows("reports"):
        result["reports"] = [queries.report_item(row) for row in queries.report_rows(db, info, account_id=account_id)]
    return result


@router.post("/accounts/{account_id}/actions", status_code=204)
def account_action(account_id: UUID, draft: AccountAction, session: UserSession = Depends(_limited_request),
                   db: Session = Depends(get_db), storage: MediaStorage = Depends(get_media_storage)):
    info = _require(db, session, write=True)
    moderator_action = draft.action in ("restrict_posting", "restore_posting", "warn") or (
        draft.action == "suspend" and draft.until is not None and draft.until <= datetime.now(UTC) + timedelta(days=7)
    )
    if not info.allows("accounts.manage") and not (moderator_action and info.allows("accounts.discipline")):
        raise HTTPException(403, "No tenés permiso para esta acción.")
    if draft.action == "delete" and not info.allows("accounts.erase"):
        raise HTTPException(403, "Esta acción requiere superadministración.")
    target = service.manage_account(db, session.account_id, account_id, draft)
    if draft.action == "delete":
        purge_after_account_deletion(db, storage, erase_account(db, target))


@router.get("/verifications")
def verifications(q: str = TERM, status: VerificationState | None = None, offset: int = OFFSET, limit: int = LIMIT,
                  session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    _require(db, session, "verification")
    return _page(queries.verification_rows(db, status=status, q=_term(q), offset=offset, limit=limit + 1), limit, offset)


@router.get("/verifications/{request_id}")
def verification(request_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    _require(db, session, "verification")
    rows = queries.verification_rows(db, request_id=request_id)
    if not rows:
        raise HTTPException(404, "Solicitud no disponible.")
    record = db.get(UnitMembership, request_id)
    return {"verification": rows[0], "reply": record.follow_up_reply if record is not None else None,
            "history": queries.audit_rows(db, resource="verification", resource_id=request_id)}


@router.post("/verifications/{request_id}/actions", status_code=204)
def verification_action(request_id: UUID, draft: VerificationAction,
                        session: UserSession = Depends(_limited_request), db: Session = Depends(get_db)):
    _require(db, session, "verification", write=True)
    service.decide_verification(db, session.account_id, request_id, draft)


@router.get("/reports")
def reports(q: str = TERM, status: ReportState | None = None, offset: int = OFFSET, limit: int = LIMIT,
            session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    info = _require(db, session, "reports")
    rows = queries.report_rows(db, info, status=status, q=_term(q), offset=offset, limit=limit + 1)
    return _page([queries.report_item(row) for row in rows], limit, offset)


@router.get("/reports/{report_id}")
def report(report_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    info = _require(db, session, "reports")
    item = db.scalar(queries.report_query(info).where(ContentReport.id == report_id))
    if item is None:
        raise HTTPException(404, "Reporte no disponible.")
    if item.priority == "sensitive" and not service.fresh_auth(session.admin_opened_at):
        raise HTTPException(403, "Volvé a confirmar tu contraseña para abrir un caso sensible.")
    (_, body, images, _), = review_report_content(db, [item])
    target_account_id = None
    if item.target_kind == "sector":
        body = db.scalar(select(CommunitySector.name).where(CommunitySector.id == item.target_id))
    if info.allows("accounts"):
        author = {
            "post": (Post.id, Post.author_account_id),
            "comment": (Comment.id, Comment.author_account_id),
            "image": (MediaAsset.id, MediaAsset.owner_account_id),
            "account": (Account.id, Account.id),
        }.get(item.target_kind)
        if author is not None:
            target_account_id = db.scalar(select(author[1]).where(author[0] == item.target_id))
    return {
        "report": queries.report_item(item), "body": body, "note": item.note, "resolution": item.resolution_note,
        "target_account_id": target_account_id,
        "images": [f"/api/v1/admin/reports/{item.id}/media/{image}" for image in images if item.resolved_at is None],
        "history": queries.audit_rows(db, resource="report", resource_id=report_id),
    }


@router.get("/reports/{report_id}/media/{media_id}")
def report_image(report_id: UUID, media_id: UUID, session: UserSession = Depends(get_current_session),
                 db: Session = Depends(get_db), storage: MediaStorage = Depends(get_media_storage)):
    info = _require(db, session, "reports")
    allow_sensitive = info.allows("reports.sensitive") and service.fresh_auth(session.admin_opened_at)
    target = pending_report_post(db, unit_ids=None, report_id=report_id, include_sensitive=allow_sensitive, media_id=media_id)
    if target is None:
        raise HTTPException(404, "Imagen no disponible.")
    try:
        content = read_image_for_review(db, storage, unit_id=target[1], post_id=target[0], media_id=media_id)
    except MediaRuleError:
        raise HTTPException(404, "Imagen no disponible.") from None
    except MediaStorageError:
        raise HTTPException(503, "El almacenamiento no está disponible.") from None
    return Response(content=content, media_type="image/webp", headers={"X-Content-Type-Options": "nosniff"})


@router.post("/reports/{report_id}/actions", status_code=204)
def report_action(report_id: UUID, draft: ReportAction, session: UserSession = Depends(_limited_request),
                  db: Session = Depends(get_db)):
    info = _require(db, session, "reports", write=True)
    service.moderate(db, session.account_id, info, report_id, draft)


@router.get("/roles")
def roles(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    _require(db, session, "roles")
    return {"roles": {role: sorted(perms) for role, perms in ROLE_PERMISSIONS.items()}, "assignments": queries.role_rows(db)}


@router.put("/roles/{account_id}", status_code=204)
def set_role(account_id: UUID, draft: ChangeRole, session: UserSession = Depends(_limited_request),
             db: Session = Depends(get_db)):
    _require(db, session, "roles", write=True)
    service.change_role(db, session.account_id, account_id, draft)


@router.get("/audit")
def audit(offset: int = OFFSET, limit: int = LIMIT, session: UserSession = Depends(get_current_session),
          db: Session = Depends(get_db)):
    _require(db, session, "audit")
    items = [AuditItem.model_validate(row) for row in queries.audit_rows(db, offset=offset, limit=limit + 1)]
    return _page(items, limit, offset)


@router.get("/catalog")
def catalog(q: str = TERM, offset: int = OFFSET, limit: int = LIMIT,
            session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    _require(db, session, "catalog")
    return _page(_groups(db, _term(q), offset=offset, limit=limit + 1), limit, offset)


def _groups(db: Session, q: str, *, offset=0, limit=5):
    stmt = select(CommunitySector.id, CommunitySector.name, OrganizationUnit.name.label("unit_name")).join(
        OrganizationUnit, OrganizationUnit.id == CommunitySector.unit_id,
    ).where(OrganizationUnit.status == UnitStatus.ACTIVE)
    if q:
        stmt = stmt.where(or_(CommunitySector.name.icontains(q, autoescape=True),
                              OrganizationUnit.name.icontains(q, autoescape=True)))
    return [dict(row) for row in db.execute(stmt.order_by(CommunitySector.name, CommunitySector.id).offset(offset).limit(limit)).mappings()]


@router.post("/search")
def search(data: SearchDraft, session: UserSession = Depends(_limited_request),
           db: Session = Depends(get_db)):
    info = _require(db, session)
    q = data.q
    results = {}
    if info.allows("accounts"):
        results["accounts"] = queries.account_rows(db, info, q=q, limit=5)
    if info.allows("verification"):
        results["verifications"] = queries.verification_rows(db, q=q, limit=5)
    if info.allows("reports"):
        results["reports"] = [queries.report_item(row) for row in queries.report_rows(db, info, q=q, limit=5)]
        posts = select(Post.id, Post.body).join(Account, Account.id == Post.author_account_id).where(
            Post.unit_id.is_(None), Post.members_since.is_not(None), Post.hidden_at.is_(None),
            Account.status == AccountStatus.ACTIVE, Post.body.icontains(q, autoescape=True),
        ).order_by(Post.created_at.desc(), Post.id.desc()).limit(5)
        results["posts"] = [{"id": id_, "snippet": body[:160]} for id_, body in db.execute(posts)]
    if info.allows("catalog"):
        results["groups"] = _groups(db, q)
    return results


@router.get("/alerts")
def alerts(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    info = _require(db, session)
    items = []
    if info.allows("verification"):
        count = queries.count(db, UnitMembership.id, UnitMembership.status == MembershipStatus.PENDING,
                              UnitMembership.review_stage.is_(None))
        if count:
            items.append({"kind": "verification_pending", "count": count})
        replied = queries.count(db, UnitMembership.id, UnitMembership.status == MembershipStatus.PENDING,
                                UnitMembership.follow_up_reply.is_not(None))
        if replied:
            items.append({"kind": "verification_reply", "count": replied})
    if info.allows("reports"):
        visible = queries.report_visibility(None, include_sensitive=info.allows("reports.sensitive"))
        for kind, criteria in (
            ("report_priority", ContentReport.priority.in_(("high", "sensitive"))),
            ("report_assigned", ContentReport.assignee_id == session.account_id),
        ):
            count = queries.count(db, ContentReport.id, visible, criteria, ContentReport.resolved_at.is_(None))
            if count:
                items.append({"kind": kind, "count": count})
    return items


@router.get("/operations")
def operations(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    _require(db, session, "operations")
    return {"postgres": check_database(), "redis": check_redis(), "registration_invite_only": settings.registration_invite_only}


@router.get("/daily")
def daily_schedule(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    _require(db, session, "content.edit")
    rows = db.execute(select(DailyScripture.day, ScriptureReference).join(
        ScriptureReference, ScriptureReference.id == DailyScripture.reference_id,
    ).order_by(DailyScripture.day.desc()).limit(30))
    return [{"day": day, "scripture": ScriptureItem.from_reference(ref)} for day, ref in rows]


@router.put("/daily/{day}", status_code=204)
def schedule_daily(day: date, draft: ScheduleDaily, session: UserSession = Depends(_limited_request),
                   db: Session = Depends(get_db)):
    _require(db, session, "content.edit", write=True)
    if db.get(ScriptureReference, draft.reference_id) is None:
        raise HTTPException(404, "Referencia no disponible.")
    set_daily_reference(db, day, draft.reference_id)
    record_event(db, session.account_id, "daily_scheduled", "public_content",
                 reason=f"{day.isoformat()} · Referencia {draft.reference_id}. {draft.reason}"[:500])
