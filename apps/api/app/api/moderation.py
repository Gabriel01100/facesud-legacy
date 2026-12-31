from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, get_passive_session, require_csrf
from app.api.media_responses import serve_media
from app.api.schemas.moderation import ModerationAccess, ReportCreate, ReviewItem, ReviewResolution
from app.api.schemas.scripture import ScriptureItem
from app.core.database import db_session
from app.media.service import MediaRuleError, review_post_asset
from app.media.storage import MediaStorage, MediaStorageError, get_media_storage
from app.models.identity import UserSession
from app.moderation.service import (
    ModerationError, moderator_units, pending_report_post, pending_reports, resolve_report, submit_report,
)

router = APIRouter(prefix="/api/v1/moderation", tags=["moderation"])


def _require_moderator(db: Session, account_id: UUID) -> list[UUID | None]:
    unit_ids = moderator_units(db, account_id)
    if not unit_ids:
        raise HTTPException(status_code=403, detail="Unit moderator permission required.")
    return unit_ids


@router.get("/access", response_model=ModerationAccess)
def get_access(
    session: UserSession = Depends(get_current_session), db: Session = db_session
) -> ModerationAccess:
    return ModerationAccess(can_review=bool(moderator_units(db, session.account_id)))


@router.post("/reports", status_code=204)
def create_report(
    data: ReportCreate, session: UserSession = Depends(require_csrf), db: Session = db_session
) -> None:
    try:
        submit_report(
            db, reporter_id=session.account_id, kind=data.target_kind, target_id=data.target_id,
            reason=data.reason, note=data.note or None,
        )
    except ModerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None


@router.get("/queue", response_model=list[ReviewItem], response_model_exclude_unset=True)
def get_queue(
    session: UserSession = Depends(get_current_session), db: Session = db_session
) -> list[ReviewItem]:
    unit_ids = _require_moderator(db, session.account_id)
    return [
        ReviewItem(
            id=report.id, target_kind=report.target_kind, body=body, reason=report.reason,
            note=report.note, created_at=report.created_at,
            image_urls=[f"/api/v1/moderation/queue/{report.id}/media/{image_id}" for image_id in image_ids],
            **({"video_url": f"/api/v1/moderation/queue/{report.id}/media/{video_id}"} if video_id else {}),
            **({"scripture": ScriptureItem.from_reference(scripture)} if scripture else {}),
        )
        for report, body, image_ids, video_id, scripture in pending_reports(db, unit_ids=unit_ids)
    ]


@router.post("/queue/{report_id}/resolve", status_code=204)
def review_report(
    report_id: UUID, data: ReviewResolution, session: UserSession = Depends(require_csrf),
    db: Session = db_session,
) -> None:
    unit_ids = _require_moderator(db, session.account_id)
    try:
        resolve_report(
            db, unit_ids=unit_ids, report_id=report_id, resolver_id=session.account_id,
            decision=data.decision, note=data.note,
        )
    except ModerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None


@router.get("/queue/{report_id}/media/{media_id}")
def review_media(
    report_id: UUID, media_id: UUID, request: Request, session: UserSession = Depends(get_passive_session),
    db: Session = db_session, storage: MediaStorage = Depends(get_media_storage),
) -> Response:
    unit_ids = _require_moderator(db, session.account_id)
    target = pending_report_post(db, unit_ids=unit_ids, report_id=report_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Media not found.")
    post_id, unit_id = target
    try:
        asset = review_post_asset(db, unit_id=unit_id, post_id=post_id, media_id=media_id)
        return serve_media(request, storage, asset)
    except MediaRuleError:
        raise HTTPException(status_code=404, detail="Media not found.") from None
    except MediaStorageError:
        raise HTTPException(status_code=503, detail="Media storage is temporarily unavailable.") from None
