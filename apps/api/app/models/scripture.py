import uuid
from datetime import date

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Identity, Index, Integer, String, text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ScriptureReference(Base):
    __tablename__ = "spiritual_references"
    __table_args__ = (
        CheckConstraint("chapter > 0 AND verse_start > 0 AND (verse_end IS NULL OR verse_end > verse_start)",
                        name="ck_spiritual_passage"),
        Index("uq_spiritual_passage_range", "path", "language", "verse_start", text("coalesce(verse_end, 0)"),
              unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(start=10000), primary_key=True)
    work: Mapped[str] = mapped_column(String(24))
    book: Mapped[str] = mapped_column(String(80))
    chapter: Mapped[int]
    verse_start: Mapped[int]
    verse_end: Mapped[int | None]
    path: Mapped[str] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(32))
    language: Mapped[str] = mapped_column(String(3))
    suggested: Mapped[bool] = mapped_column(Boolean, server_default=true())


class DailyScripture(Base):
    __tablename__ = "spiritual_daily_scriptures"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    reference_id: Mapped[int] = mapped_column(ForeignKey("spiritual_references.id", ondelete="RESTRICT"))


class ScriptureFavorite(Base):
    __tablename__ = "spiritual_favorites"

    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True)
    reference_id: Mapped[int] = mapped_column(ForeignKey("spiritual_references.id", ondelete="RESTRICT"), primary_key=True)


class ScriptureCollection(Base):
    __tablename__ = "spiritual_collections"
    __table_args__ = (
        CheckConstraint("visibility IN ('private', 'public')", name="ck_spiritual_collection_visibility"),
        Index("ix_spiritual_public_collections", "name", "id", postgresql_where=text("visibility = 'public'"),
              sqlite_where=text("visibility = 'public'")),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(300))
    visibility: Mapped[str] = mapped_column(String(7), server_default="private")


class ScriptureCollectionItem(Base):
    __tablename__ = "spiritual_collection_items"

    collection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("spiritual_collections.id", ondelete="CASCADE"), primary_key=True,
    )
    reference_id: Mapped[int] = mapped_column(ForeignKey("spiritual_references.id", ondelete="RESTRICT"), primary_key=True)
