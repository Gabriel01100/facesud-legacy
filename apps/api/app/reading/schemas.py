from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.study.schemas import ReferenceId, ReminderItem, StudySchema, Title

Frequency = Literal["daily", "weekly", "weekdays", "custom"]
RunStatus = Literal["active", "paused", "completed", "canceled"]
StepStatus = Literal["pending", "in_progress", "completed"]
Category = Literal["personal", "facesud", "official"]


class MilestoneDraft(StudySchema):
    title: Title
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    day_offset: int = Field(default=0, ge=0, le=3650, strict=True)
    reference_ids: list[ReferenceId] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def unique_references(self):
        if len(set(self.reference_ids)) != len(self.reference_ids):
            raise ValueError("Las referencias de un hito deben ser únicas.")
        return self


class PlanDraft(StudySchema):
    title: Title
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    objective: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    estimated_days: int = Field(ge=1, le=3650, strict=True)
    preferred_start: date | None = None
    frequency: Frequency = "daily"
    weekdays: list[Annotated[int, Field(ge=0, le=6, strict=True)]] = Field(default_factory=list, max_length=7)
    milestones: list[MilestoneDraft] = Field(default_factory=list, max_length=60)

    @model_validator(mode="after")
    def validate_schedule(self):
        if (self.frequency == "weekdays") != bool(self.weekdays) or len(set(self.weekdays)) != len(self.weekdays):
            raise ValueError("Elegí días de la semana solo con la frecuencia correspondiente.")
        if self.frequency == "custom" and self.milestones:
            offsets = [milestone.day_offset for milestone in self.milestones]
            if offsets != sorted(offsets) or offsets[-1] >= self.estimated_days:
                raise ValueError("Ordená los días personalizados dentro de la duración del plan.")
        return self


class PlanItem(PlanDraft):
    id: UUID
    category: Category
    source_url: str | None
    editable: bool


class StartRun(StudySchema):
    start_date: date | None = None


class RunAction(StudySchema):
    action: Literal["pause", "resume", "cancel", "complete"]


class StepUpdate(StudySchema):
    status: StepStatus | None = None
    scheduled_date: date | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] | None = None
    studied_ids: list[ReferenceId] | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def validate_change(self):
        if not any(value is not None for value in (self.status, self.scheduled_date, self.note, self.studied_ids)):
            raise ValueError("Ingresá un cambio.")
        if self.studied_ids is not None and len(set(self.studied_ids)) != len(self.studied_ids):
            raise ValueError("Marcá cada escritura una sola vez.")
        return self


class StepItem(StudySchema):
    id: UUID
    position: int
    title: str
    description: str
    reference_ids: list[int]
    studied_ids: list[int]
    status: StepStatus
    scheduled_date: date
    started_at: datetime | None
    completed_at: datetime | None
    overdue: bool
    note: str


class RunItem(StudySchema):
    id: UUID
    plan_id: UUID
    title: str
    description: str
    objective: str
    status: RunStatus
    start_date: date
    estimated_end: date
    ended_at: datetime | None
    completed_count: int
    total: int
    next_step: StepItem | None
    last_completed: StepItem | None
    goal_id: UUID | None
    restart_of: UUID | None


class RunDetail(RunItem):
    steps: list[StepItem]
    reminder: ReminderItem | None


class GoalLink(StudySchema):
    goal_id: UUID | None = None
