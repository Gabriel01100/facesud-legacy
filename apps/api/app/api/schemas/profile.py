from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.api.schemas.username import Username


IdentityDisplay = Literal["name", "username", "both"]
MemberLabel = Literal["member", "young_man", "jas", "mas"]


def normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    return " ".join(value.split()) or None


DisplayName = Annotated[
    Annotated[str, StringConstraints(min_length=2, max_length=60)] | None,
    AfterValidator(normalize_optional_text),
]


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


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: DisplayName = None
    identity_display: IdentityDisplay = "both"
    username: Username | None = None
    bio: str | None = Field(default=None, max_length=280)

    calling: str | None = Field(default=None, max_length=100)
    member_label: MemberLabel = "member"
    mission: MissionDetails | None = None
    presentation: PresentationFields | None = None

    @field_validator("bio", "calling")
    @classmethod
    def normalize_profile_text(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)

    @field_validator("username")
    @classmethod
    def prevent_removing_username(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("El nombre de usuario es obligatorio.")
        return value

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
    identity_display: IdentityDisplay = "both"
    account_created_at: datetime
    community_unit: dict[str, str] | None = None
