from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.api.schemas.scripture import ScriptureItem
from app.moderation.service import Decision, ReportReason
from app.social.content import TargetKind

Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^[^\x00]*$")]


class ReportReasonDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: ReportReason
    note: Note | None = None


class ReportCreate(ReportReasonDraft):
    target_kind: Literal["post", "comment", "image", "sector"]
    target_id: UUID


class ReviewResolution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ReviewItem(BaseModel):
    id: UUID
    target_kind: TargetKind
    body: str | None
    scripture: ScriptureItem | None = None
    reason: ReportReason
    note: str | None
    image_urls: list[str]
    video_url: str | None = None
    created_at: datetime


class ModerationAccess(BaseModel):
    can_review: bool
