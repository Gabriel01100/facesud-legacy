from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, field_validator, model_validator

EntryKind = Literal["journal", "note", "question"]
GoalStatus = Literal["active", "paused", "completed"]
ActivityKind = Literal["scripture_opened", "favorite_saved", "journal_created", "note_created",
                       "question_created", "collection_opened", "collection_updated", "goal_completed",
                       "plan_started", "milestone_completed", "plan_paused", "plan_resumed", "plan_completed", "plan_canceled"]
ReferenceId = Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class StudySchema(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    @field_validator("*", mode="before")
    @classmethod
    def reject_null_bytes(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("El texto contiene caracteres no válidos.")
        return value


class EntryDraft(StudySchema):
    kind: EntryKind
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)]
    reference_ids: list[ReferenceId] = Field(default_factory=list, max_length=20)
    collection_ids: list[UUID] = Field(default_factory=list, max_length=10)
    question_status: Literal["pending", "answered"] | None = None
    conclusion: Annotated[str, StringConstraints(strip_whitespace=True, max_length=12000)] = ""

    @model_validator(mode="after")
    def validate_kind(self):
        if len(set(self.reference_ids)) != len(self.reference_ids) or len(set(self.collection_ids)) != len(self.collection_ids):
            raise ValueError("Las referencias y colecciones deben ser únicas.")
        if self.kind == "note" and len(self.reference_ids) > 1:
            raise ValueError("Podés elegir hasta una escritura para la nota.")
        if self.kind == "question":
            if self.question_status is None:
                self.question_status = "pending"
        elif self.question_status is not None or self.conclusion:
            raise ValueError("El estado y la conclusión corresponden a preguntas.")
        return self


class EntryItem(EntryDraft):
    id: UUID
    created_at: datetime
    updated_at: datetime


class EntrySearch(StudySchema):
    kind: EntryKind
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    reference_id: ReferenceId | None = None
    collection_id: UUID | None = None
    order: Literal["recent", "oldest"] = "recent"
    offset: int = Field(default=0, ge=0, le=2_147_483_500)


class GoalDraft(StudySchema):
    title: Title
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    start_date: date
    target_date: date | None = None
    frequency: Literal["none", "daily", "weekly"] = "none"
    target: int = Field(strict=True, ge=1, le=10000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.target_date and self.target_date < self.start_date:
            raise ValueError("La fecha objetivo debe ser igual o posterior a la fecha de inicio.")
        return self


class GoalItem(GoalDraft):
    id: UUID
    reading_run_id: UUID | None = None
    status: GoalStatus
    progress: int
    created_at: datetime


class GoalAction(StudySchema):
    action: Literal["pause", "resume", "advance", "complete"]
    amount: int | None = Field(default=None, strict=True, ge=1, le=10000)
    expected_progress: int | None = Field(default=None, strict=True, ge=0, le=10000)

    @model_validator(mode="after")
    def validate_amount(self):
        if self.action == "advance":
            if self.amount is None or self.expected_progress is None:
                raise ValueError("Indicá el avance y el progreso actual.")
        elif self.amount is not None or self.expected_progress is not None:
            raise ValueError("Indicá el avance solo al registrar progreso.")
        return self


class ActivityItem(StudySchema):
    day: date
    kind: ActivityKind
    target_id: str
    occurred_at: datetime


class Visit(StudySchema):
    kind: Literal["scripture", "collection"]
    reference_id: ReferenceId | None = None
    collection_id: UUID | None = None

    @model_validator(mode="after")
    def validate_target(self):
        if self.kind == "scripture" and self.reference_id is not None and self.collection_id is None:
            return self
        if self.kind == "collection" and self.collection_id is not None and self.reference_id is None:
            return self
        raise ValueError("Elegí una referencia o una colección.")


class ReminderDraft(StudySchema):
    title: Title
    start_date: date
    at_time: time
    frequency: Literal["once", "daily", "weekly"]
    enabled: bool = True

    @field_validator("at_time")
    @classmethod
    def validate_time(cls, value):
        if value.tzinfo is not None or value.second or value.microsecond:
            raise ValueError("Ingresá una hora local con precisión de minutos.")
        return value


class ReminderItem(ReminderDraft):
    id: UUID
    reading_run_id: UUID | None = None


class Summary(StudySchema):
    journal: list[EntryItem]
    notes: list[EntryItem]
    questions: list[EntryItem]
    goals: list[GoalItem]
    activity: list[ActivityItem]


class TalkScripture(BaseModel):
    kind: Literal["scripture"]
    reference_id: int = Field(gt=0, le=2_147_483_647)
    note: Annotated[str, StringConstraints(max_length=2000)] = ""


class TalkResource(BaseModel):
    kind: Literal["resource"]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    url: HttpUrl
    note: Annotated[str, StringConstraints(max_length=2000)] = ""

    @field_validator("url")
    @classmethod
    def church_url(cls, url):
        domain = "churchofjesuschrist.org"
        if (url.scheme != "https" or url.username or url.password or url.port != 443
                or not (url.host == domain or (url.host or "").endswith("." + domain))):
            raise ValueError("Usá un enlace HTTPS oficial de la Iglesia.")
        return url


class TalkDraft(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    talk_date: date | None = None
    thoughts: Annotated[str, StringConstraints(max_length=12000)] = ""
    body: Annotated[str, StringConstraints(max_length=30000)] = ""
    sources: list[Annotated[TalkScripture | TalkResource, Field(discriminator="kind")]] = Field(
        default_factory=list, max_length=40,
    )

    @field_validator("title", "thoughts", "body")
    @classmethod
    def valid_text(cls, value):
        if "\x00" in value:
            raise ValueError("Texto inválido.")
        return value


class TalkItem(TalkDraft):
    model_config = ConfigDict(from_attributes=True)
    id: UUID



class TalkSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    talk_date: date | None
