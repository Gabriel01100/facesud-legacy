from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from app.models.identity import AccountStatus

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator

Role = Literal["administrator", "moderator", "support", "verifier", "editor", "analyst"]
VerificationState = Literal["pending", "in_review", "needs_info", "approved", "rejected", "revoked"]
ReportState = Literal["pending", "in_review", "needs_info", "resolved", "dismissed"]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class AdminDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def validate_text(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Texto inválido")
        return value


class EnterPanel(AdminDraft):
    password: SecretStr = Field(min_length=1, max_length=1024)


class ChangeRole(AdminDraft):
    role: Role | None
    reason: Reason


class AccountAction(AdminDraft):
    action: Literal["suspend", "reactivate", "disable", "restrict_posting", "restore_posting", "warn", "delete"]
    until: AwareDatetime | None = None
    reason: Reason


class VerificationAction(AdminDraft):
    action: Literal["in_review", "needs_info", "approve", "reject", "note"]
    reason: Reason


class ReportAction(AdminDraft):
    action: Literal["pending", "in_review", "needs_info", "claim", "assign", "escalate", "escalate_sensitive", "hide", "dismiss"]
    assignee_id: UUID | None = None
    reason: Reason


class AuditItem(BaseModel):
    id: UUID
    actor_id: UUID
    action: str
    resource: str
    resource_id: UUID | None
    outcome: str
    reason: str | None
    created_at: datetime


class SearchDraft(AdminDraft):
    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=320)]


class AccountFilters(AdminDraft):
    q: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320)] = ""
    status: AccountStatus | None = None
    verified: bool | None = None
    since: date | None = None
    until: date | None = None


class ScheduleDaily(AdminDraft):
    reference_id: int = Field(ge=1, le=2_147_483_647)
    reason: Reason
