import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.api.schemas.media import PostMediaResponse
from app.api.schemas.scripture import ScriptureItem
from app.social.visibility import PostAudience


class PostDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(default="", max_length=2000)
    scripture_id: int | None = Field(default=None, strict=True, ge=1, le=2_147_483_647)
    unit_id: uuid.UUID | None = None
    sector_id: uuid.UUID | None = None
    audience: PostAudience = "community"

    @model_validator(mode="after")
    def validate_audience(self):
        if self.sector_id is not None and (self.unit_id is None or self.audience != "community"):
            raise ValueError("Elegí la comunidad del sector.")
        if self.audience != "community" and self.unit_id is not None:
            raise ValueError("Las publicaciones de Inicio no se asignan a una comunidad.")
        if self.scripture_id is not None and self.audience == "community":
            raise ValueError("Las escrituras se comparten en Inicio.")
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
    updated_at: datetime
    scripture: ScriptureItem | None = None
    sector_id: uuid.UUID | None = None
    author: PostAuthorResponse
    is_mine: bool
    comment_count: int = 0
    reaction_count: int = 0
    is_reacted: bool = False
    images: list[PostMediaResponse] = Field(default_factory=list)
    video: PostMediaResponse | None = None


class FeedResponse(BaseModel):
    items: list[PostResponse]
    next_before: datetime | None
    next_before_id: uuid.UUID | None


class HomeFeedCursor(BaseModel):
    as_of: datetime
    before_score: int
    before: datetime
    before_id: uuid.UUID


class HomeFeedResponse(BaseModel):
    items: list[PostResponse]
    next_cursor: HomeFeedCursor | None
    can_publish: bool
