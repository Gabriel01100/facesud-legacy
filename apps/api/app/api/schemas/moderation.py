from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.moderation.service import Decision, ReportReason
from app.social.moderation import TargetKind

Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_kind: TargetKind
    target_id: UUID
    reason: ReportReason
    note: Note | None = None


class ReviewResolution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ReviewItem(BaseModel):
    id: UUID
    target_kind: TargetKind
    body: str | None
    reason: ReportReason
    note: str | None
    image_urls: list[str]
    created_at: datetime


class ModerationAccess(BaseModel):
    can_review: bool
