from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.scripture import ScriptureReference
from app.spiritual.catalog import official_url

Work = Literal["old_testament", "new_testament", "book_of_mormon", "doctrine_covenants", "pearl_great_price"]


class ScriptureBookItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    work: Work
    name: str
    chapters: int


class ScriptureSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    book_code: str = Field(min_length=1, max_length=32)
    chapter: int = Field(ge=1, le=150, strict=True)
    verse_start: int = Field(ge=1, le=176, strict=True)
    verse_end: int | None = Field(default=None, ge=1, le=176, strict=True)


class ScriptureItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    work: Work
    book: str
    chapter: int
    verse_start: int
    verse_end: int | None
    source: str
    language: str
    official_url: str

    @classmethod
    def from_reference(cls, reference: ScriptureReference):
        return cls.model_validate({
            field: official_url(reference) if field == "official_url" else getattr(reference, field)
            for field in cls.model_fields
        })


class DailyVerse(BaseModel):
    text: str
    edition: str
    source_url: str


class DailyItem(BaseModel):
    day: date
    timezone: str
    scripture: ScriptureItem
    excerpt: DailyVerse | None = None


class CollectionDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    visibility: Literal["private", "public"] = "private"


class CollectionItem(CollectionDraft):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class PublicCollection(CollectionItem):
    references: list[ScriptureItem]
