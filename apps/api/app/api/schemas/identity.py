from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.api.schemas.profile import DisplayName
from app.api.schemas.username import Username


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=1024)

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_email_field(cls, data):
        if isinstance(data, dict) and "identifier" not in data and "email" in data:
            return {**data, "identifier": data["email"]}
        return data


class BirthDateRequest(BaseModel):
    birth_date: date


class RegisterRequest(BirthDateRequest):
    email: EmailStr
    username: Username
    display_name: DisplayName = None
    password: str = Field(min_length=12, max_length=1024)
    invitation_token: str | None = Field(default=None, min_length=32, max_length=128)


class InvitationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    expires_at: datetime


class IssuedInvitation(InvitationSummary):
    url: str


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=32, max_length=128)


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class MessageResponse(BaseModel):
    message: str


class AuthenticatedAccount(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    username: str | None


class LoginResponse(AuthenticatedAccount):
    csrf_token: str


class CsrfTokenResponse(BaseModel):
    csrf_token: str


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    new_password: str = Field(min_length=12, max_length=1024)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)
