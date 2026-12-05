import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator


MemberLabel = Literal["member", "young_man", "jas", "mas"]


class MissionDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    place: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    start: date
    end: date

    @model_validator(mode="after")
    def validate_order(self):
        if self.end < self.start:
            raise ValueError("Mission end date must be on or after its start date.")
        return self


class PresentationFields(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    member_activity: Literal["active", "inactive"] | None = None
    presentation_age: int | None = Field(default=None, strict=True, ge=12, le=120)
    temple_recommend: bool | None = Field(default=None, strict=True)
    marital_status: Literal["married", "single", "widowed", "divorced"] | None = None


class ProfilePresentation(PresentationFields):
    presentation_visibility: Literal["private", "friends"] = "private"


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=2, max_length=60)
    username: str | None = Field(default=None, min_length=3, max_length=24)
    bio: str | None = Field(default=None, max_length=280)

    calling: str | None = Field(default=None, max_length=100)
    member_label: MemberLabel = "member"
    mission: MissionDetails | None = None
    presentation: ProfilePresentation | None = None

    @field_validator("display_name", "bio", "calling")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        return normalized or None

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().removeprefix("@").lower()
        if not re.fullmatch(r"[a-z0-9_]{3,24}", normalized):
            raise ValueError("Username must contain 3-24 lowercase letters, numbers or underscores.")
        return normalized

    @model_validator(mode="after")
    def require_at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError("At least one profile field must be provided.")
        return self


class CommunityProfileResponse(BaseModel):
    display_name: str | None
    username: str | None
    bio: str | None
    avatar_url: str | None
    calling: str | None = None
    member_label: MemberLabel = "member"
    mission: MissionDetails | None = None
    presentation: PresentationFields | None = None


class ProfileResponse(CommunityProfileResponse):
    presentation: ProfilePresentation | None = None
    account_created_at: datetime
    community_unit: dict[str, str] | None = None
