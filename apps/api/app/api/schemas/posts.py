import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.api.schemas.media import PostMediaResponse
from app.api.schemas.scripture import ScriptureItem


class PostDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(default="", max_length=2000)
    scripture_id: int | None = Field(default=None, strict=True, ge=1, le=2_147_483_647)
    unit_id: uuid.UUID | None = None
    sector_id: uuid.UUID | None = None
    audience: Literal["community", "friends"] = "community"

    @model_validator(mode="after")
    def validate_audience(self):
        if self.sector_id is not None and (self.unit_id is None or self.audience != "community"):
            raise ValueError("Elegí la comunidad del sector.")
        if self.audience == "friends" and self.unit_id is not None:
            raise ValueError("Friends-only posts do not belong to a community.")
        if self.scripture_id is not None and self.audience != "friends":
            raise ValueError("Las escrituras se comparten en el feed de amigos.")
        self.body = self.body.strip()
        return self


class PostCreateRequest(PostDraft):
    @model_validator(mode="after")
    def validate_content(self):
        if not self.body and self.scripture_id is None:
            raise ValueError("Post content cannot be empty.")
        return self


class PostAuthorResponse(BaseModel):
    avatar_url: str | None = None
    display_name: str | None
    username: str | None


class PostResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    body: str
    created_at: datetime
    scripture: ScriptureItem | None = None
    sector_id: uuid.UUID | None = None
    author: PostAuthorResponse
    is_mine: bool
    comment_count: int = 0
    reaction_count: int = 0
    is_reacted: bool = False
    images: list[PostMediaResponse] = Field(default_factory=list)


class FeedResponse(BaseModel):
    items: list[PostResponse]
    next_before: datetime | None
    next_before_id: uuid.UUID | None
