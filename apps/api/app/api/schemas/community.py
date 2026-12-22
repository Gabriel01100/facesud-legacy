import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.models.community import MembershipStatus, UnitType


class UnitDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    administrative_area: str | None = Field(default=None, max_length=120)
    locality: str | None = Field(default=None, max_length=120)

    @field_validator("name", "administrative_area", "locality", mode="before")
    @classmethod
    def normalize_text(cls, value):
        if not isinstance(value, str):
            return value
        if "\x00" in value:
            raise ValueError("Texto no válido.")
        return " ".join(value.split()) or None


class UnitCreateRequest(UnitDetails):
    unit_type: UnitType
    country_code: str = Field(min_length=2, max_length=2)
    parent_id: uuid.UUID | None = None

    @field_validator("country_code")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", normalized):
            raise ValueError("Country code must use ISO 3166-1 alpha-2.")
        return normalized


class UnitResponse(BaseModel):
    id: uuid.UUID
    parent_id: uuid.UUID | None
    unit_type: UnitType
    name: str
    country_code: str
    administrative_area: str | None
    locality: str | None


class UnitCreatedResponse(UnitResponse):
    joined: bool


class MembershipRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_id: uuid.UUID


class MembershipReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: MembershipStatus
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("decision")
    @classmethod
    def allowed_decision(cls, value):
        if value not in {MembershipStatus.APPROVED, MembershipStatus.REJECTED}:
            raise ValueError("Decision must be approved or rejected.")
        return value


class MembershipReply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, pattern=r"^[^\x00]*$")]


class MembershipResponse(BaseModel):
    review_stage: str | None = None
    follow_up: str | None = None
    id: uuid.UUID
    unit: UnitResponse
    status: MembershipStatus
    requested_at: datetime
    reviewed_at: datetime | None
    provisional: bool = True


class ReviewQueueItem(BaseModel):
    id: uuid.UUID
    unit: UnitResponse
    status: MembershipStatus
    requested_at: datetime
    account_reference: str

class DirectoryMember(BaseModel):
    display_name: str | None
    username: str | None


class SectorDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=300)

    @field_validator("name", "description")
    @classmethod
    def valid_text(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Texto no válido.")
        return value


class SectorItem(SectorDraft):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
