import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.media.service import list_post_media
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.moderation import ContentReport
from app.models.post import Post
from app.models.scripture import ScriptureReference
from app.social.content import TargetKind, visible_content_author
from app.social.moderation import hide_content, review_bodies
from app.social.service import SocialRuleError

ReportReason = Literal["spam", "harassment", "inappropriate", "other"]
Decision = Literal["dismiss", "hide"]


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


def _unit_scope(unit_ids: list[uuid.UUID | None]):
    community = ContentReport.unit_id.in_([unit_id for unit_id in unit_ids if unit_id is not None])
    return or_(community, ContentReport.unit_id.is_(None)) if None in unit_ids else community


def submit_report(
    db: Session, *, reporter_id: uuid.UUID, kind: TargetKind, target_id: uuid.UUID,
    reason: ReportReason, note: str | None,
) -> None:
    try:
        _, unit_id = visible_content_author(db, kind=kind, target_id=target_id, viewer_id=reporter_id)
    except SocialRuleError:
        raise ModerationError(404, "Content not found.") from None
    existing = db.scalar(
        select(ContentReport.id).where(
            ContentReport.reporter_id == reporter_id,
            ContentReport.target_kind == kind,
            ContentReport.target_id == target_id,
        )
    )
    if existing is None:
        db.add(ContentReport(
            unit_id=unit_id, reporter_id=reporter_id, target_kind=kind, target_id=target_id, reason=reason, note=note
        ))
        db.flush()


def pending_reports(
    db: Session, *, unit_ids: list[uuid.UUID | None],
) -> list[tuple[ContentReport, str | None, list[uuid.UUID], ScriptureReference | None]]:
    reports = db.scalars(
        select(ContentReport)
        .where(_unit_scope(unit_ids), ContentReport.resolved_at.is_(None))
        .order_by(ContentReport.created_at, ContentReport.id)
        .limit(50)
    ).all()
    targets_by_unit = defaultdict(list)
    for report in reports:
        targets_by_unit[report.unit_id].append((report.target_kind, report.target_id))
    bodies = {}
    for unit_id, targets in targets_by_unit.items():
        bodies.update(review_bodies(db, unit_id=unit_id, targets=targets))
    post_ids = [target_id for kind, target_id in bodies if kind == "post"]
    images = list_post_media(db, post_ids)
    scriptures = dict(db.execute(
        select(Post.id, ScriptureReference).join(ScriptureReference, ScriptureReference.id == Post.scripture_id)
        .where(Post.id.in_(post_ids))
    ).all()) if post_ids else {}
    image_ids = {("post", post_id): [image.id for image in assets] for post_id, assets in images.items()}
    return [
        (
            report,
            bodies.get((report.target_kind, report.target_id)),
            image_ids.get((report.target_kind, report.target_id), []),
            scriptures.get(report.target_id) if report.target_kind == "post" else None,
        )
        for report in reports
    ]


def pending_report_post(db: Session, *, unit_ids: list[uuid.UUID | None], report_id: uuid.UUID):
    return db.execute(
        select(ContentReport.target_id, ContentReport.unit_id).where(
            ContentReport.id == report_id, _unit_scope(unit_ids),
            ContentReport.target_kind == "post", ContentReport.resolved_at.is_(None),
        )
    ).one_or_none()


def resolve_report(
    db: Session, *, unit_ids: list[uuid.UUID | None], report_id: uuid.UUID, resolver_id: uuid.UUID,
    decision: Decision, note: str,
) -> None:
    report = db.scalar(
        select(ContentReport)
        .where(ContentReport.id == report_id, _unit_scope(unit_ids))
        .with_for_update()
    )
    if report is None:
        raise ModerationError(404, "Report not found.")
    if report.resolved_at is not None:
        if report.decision == decision and report.resolution_note == note and report.resolver_id == resolver_id:
            return
        raise ModerationError(409, "The report was already resolved.")
    resolved_at = datetime.now(UTC)
    if decision == "hide" and not hide_content(
        db, kind=report.target_kind, target_id=report.target_id, unit_id=report.unit_id, hidden_at=resolved_at
    ):
        raise ModerationError(409, "Content no longer exists. Dismiss the report instead.")
    report.decision = decision
    report.resolution_note = note
    report.resolver_id = resolver_id
    report.resolved_at = resolved_at
    db.flush()
