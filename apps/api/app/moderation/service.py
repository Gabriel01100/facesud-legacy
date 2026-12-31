import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import or_, select, true
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.admin.audit import record_event
from app.community.access import has_unit_access
from app.core.config import settings
from app.media.service import list_post_media
from app.models.community import CommunitySector, MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.media import MediaAsset
from app.models.moderation import ContentReport
from app.models.post import Post
from app.models.scripture import ScriptureReference
from app.social.content import visible_content_author
from app.social.moderation import hide_content, review_bodies
from app.social.service import SocialRuleError

ReportReason = Literal["spam", "harassment", "inappropriate", "impersonation", "minor_safety", "other"]
Decision = Literal["dismiss", "hide"]
ReportTarget = Literal["post", "comment", "account", "image", "sector"]


class ModerationError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def moderator_units(db: Session, account_id: uuid.UUID) -> list[uuid.UUID | None]:
    assignments = settings.moderation_unit_accounts or {}
    assigned = [unit_id for unit_id, accounts in assignments.items() if account_id in accounts]
    authorized: list[uuid.UUID | None] = [None] if account_id in (settings.personal_moderator_accounts or set()) else []
    if not assigned:
        return authorized
    authorized.extend(db.scalars(
        select(UnitMembership.unit_id)
        .join(OrganizationUnit, OrganizationUnit.id == UnitMembership.unit_id)
        .where(
            UnitMembership.account_id == account_id,
            UnitMembership.status == MembershipStatus.APPROVED,
            OrganizationUnit.status == UnitStatus.ACTIVE,
            UnitMembership.unit_id.in_(assigned),
        )
    ))
    return authorized


def report_visibility(unit_ids: list[uuid.UUID | None] | None, *, include_sensitive: bool = False):
    scoped = true() if unit_ids is None else _unit_scope(unit_ids) & ContentReport.target_kind.in_(("post", "comment"))
    return scoped if include_sensitive else scoped & or_(ContentReport.priority.is_(None), ContentReport.priority != "sensitive")


def _unit_scope(unit_ids: list[uuid.UUID | None]):
    community = ContentReport.unit_id.in_([unit_id for unit_id in unit_ids if unit_id is not None])
    return or_(community, ContentReport.unit_id.is_(None)) if None in unit_ids else community


def submit_report(
    db: Session, *, reporter_id: uuid.UUID, kind: Literal["post", "comment", "image", "sector"], target_id: uuid.UUID,
    reason: ReportReason, note: str | None,
) -> None:
    if kind == "sector":
        unit_id = db.scalar(select(CommunitySector.unit_id).where(
            CommunitySector.id == target_id, has_unit_access(reporter_id, CommunitySector.unit_id),
        ))
        if unit_id is None:
            raise ModerationError(404, "Grupo no disponible.")
    else:
        post_id = db.scalar(select(MediaAsset.post_id).where(MediaAsset.id == target_id, MediaAsset.purpose == "post_image")) if kind == "image" else target_id
        if post_id is None:
            raise ModerationError(404, "Imagen no disponible.")
        try:
            _, unit_id = visible_content_author(
                db, kind="post" if kind == "image" else kind, target_id=post_id, viewer_id=reporter_id,
            )
        except SocialRuleError:
            raise ModerationError(404, "Content not found.") from None
    _store_report(db, reporter_id, kind, target_id, reason, note, unit_id)


def report_visible_account(
    db: Session, *, reporter_id: uuid.UUID, target_id: uuid.UUID, reason: ReportReason, note: str | None,
) -> None:
    if target_id == reporter_id:
        raise ModerationError(422, "No podés reportar tu propio perfil.")
    _store_report(db, reporter_id, "account", target_id, reason, note, None)


def _store_report(db, reporter_id, kind, target_id, reason, note, unit_id):
    if reason != "minor_safety" and db.scalar(select(ContentReport.id).where(
        ContentReport.reporter_id == reporter_id, ContentReport.target_kind == kind, ContentReport.target_id == target_id,
    ).limit(1)) is not None:
        return

    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    statement = insert(ContentReport).values(
        unit_id=unit_id, reporter_id=reporter_id, target_kind=kind, target_id=target_id, reason=reason, note=note,
        priority="sensitive" if reason == "minor_safety" else None,
    )
    open_case = {
        "index_elements": ["reporter_id", "target_kind", "target_id"],
        "index_where": ContentReport.resolved_at.is_(None),
    }
    if reason == "minor_safety":
        statement = statement.on_conflict_do_update(
            **open_case,
            set_={"priority": "sensitive", "reason": reason, "note": note, "assignee_id": None},
            where=or_(
                ContentReport.priority.is_(None), ContentReport.priority != "sensitive",
            ),
        )
    else:
        statement = statement.on_conflict_do_nothing(**open_case)
    db.execute(statement)


def pending_reports(
    db: Session, *, unit_ids: list[uuid.UUID | None],
) -> list[tuple[ContentReport, str | None, list[uuid.UUID], uuid.UUID | None, ScriptureReference | None]]:
    reports = db.scalars(
        select(ContentReport)
        .where(report_visibility(unit_ids), ContentReport.resolved_at.is_(None))
        .order_by(ContentReport.created_at, ContentReport.id)
        .limit(50)
    ).all()
    return review_report_content(db, reports)


def review_report_content(db: Session, reports: list[ContentReport]):
    targets_by_unit = defaultdict(list)
    for report in reports:
        if report.target_kind in ("post", "comment"):
            targets_by_unit[report.unit_id].append((report.target_kind, report.target_id))
    bodies = {}
    for unit_id, targets in targets_by_unit.items():
        bodies.update(review_bodies(db, unit_id=unit_id, targets=targets))
    post_ids = [target_id for kind, target_id in bodies if kind == "post"]
    media = list_post_media(db, post_ids)
    scriptures = dict(db.execute(
        select(Post.id, ScriptureReference).join(ScriptureReference, ScriptureReference.id == Post.scripture_id)
        .where(Post.id.in_(post_ids))
    ).all()) if post_ids else {}
    image_ids = {("post", post_id): [asset.id for asset in assets if asset.purpose == "post_image"]
                 for post_id, assets in media.items()}
    video_ids = {post_id: asset.id for post_id, assets in media.items()
                 for asset in assets if asset.purpose == "post_video"}
    image_ids.update({
        ("image", image_id): [image_id]
        for image_id in db.scalars(select(MediaAsset.id).where(MediaAsset.id.in_(
            [item.target_id for item in reports if item.target_kind == "image"],
        )))
    })
    return [
        (
            report,
            bodies.get((report.target_kind, report.target_id)),
            image_ids.get((report.target_kind, report.target_id), []),
            video_ids.get(report.target_id) if report.target_kind == "post" else None,
            scriptures.get(report.target_id) if report.target_kind == "post" else None,
        )
        for report in reports
    ]


def pending_report_post(db: Session, *, unit_ids: list[uuid.UUID | None] | None, report_id: uuid.UUID,
                        include_sensitive: bool = False, media_id: uuid.UUID | None = None):
    report = db.scalar(select(ContentReport).where(
        ContentReport.id == report_id, report_visibility(unit_ids, include_sensitive=include_sensitive),
        ContentReport.resolved_at.is_(None),
    ))
    if report is None:
        return None
    if report.target_kind == "post":
        return report.target_id, report.unit_id
    if report.target_kind == "image" and report.target_id == media_id:
        post_id = db.scalar(select(MediaAsset.post_id).where(MediaAsset.id == media_id))
        return (post_id, report.unit_id) if post_id else None
    return None


def resolve_report(
    db: Session, *, unit_ids: list[uuid.UUID | None] | None, report_id: uuid.UUID, resolver_id: uuid.UUID,
    decision: Decision, note: str, include_sensitive: bool = False,
) -> None:
    report = db.scalar(
        select(ContentReport)
        .where(ContentReport.id == report_id, report_visibility(unit_ids, include_sensitive=include_sensitive))
        .with_for_update()
    )
    if report is None:
        raise ModerationError(404, "Report not found.")
    if report.resolved_at is not None:
        if report.decision == decision and report.resolution_note == note and report.resolver_id == resolver_id:
            return
        raise ModerationError(409, "The report was already resolved.")
    resolved_at = datetime.now(UTC)
    if decision == "hide":
        kind, target_id = report.target_kind, report.target_id
        if kind == "image":
            target_id = db.scalar(select(MediaAsset.post_id).where(MediaAsset.id == target_id))
            kind = "post"
        if kind not in ("post", "comment"):
            raise ModerationError(409, "Este tipo de reporte no admite ocultar contenido.")
        if target_id is None or not hide_content(db, kind=kind, target_id=target_id, unit_id=report.unit_id, hidden_at=resolved_at):
            raise ModerationError(409, "Content no longer exists. Dismiss the report instead.")
    record_event(db, resolver_id, f"report_{decision}", "report", report.id, reason=note)
    report.review_stage = None
    report.decision = decision
    report.resolution_note = note
    report.resolver_id = resolver_id
    report.resolved_at = resolved_at
    db.flush()
