from datetime import date, datetime, time
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class StudyEntry(Base):
    __tablename__ = "study_entries"
    __table_args__ = (
        CheckConstraint("kind IN ('journal', 'note', 'question')", name="ck_study_entry_kind"),
        CheckConstraint(
            "(kind = 'note' OR note_reference_id IS NULL) AND "
            "((kind = 'question' AND question_status IN ('pending', 'answered') AND question_status IS NOT NULL) OR "
            "(kind <> 'question' AND question_status IS NULL AND conclusion = ''))",
            name="ck_study_entry_fields",
        ),
        Index("ix_study_entries_account_kind_date", "account_id", "kind", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    question_status: Mapped[str | None] = mapped_column(String(8))
    conclusion: Mapped[str] = mapped_column(Text)
    note_reference_id: Mapped[int | None] = mapped_column(ForeignKey("spiritual_references.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StudyEntryReference(Base):
    __tablename__ = "study_entry_references"

    entry_id: Mapped[UUID] = mapped_column(ForeignKey("study_entries.id", ondelete="CASCADE"), primary_key=True)
    reference_id: Mapped[int] = mapped_column(
        ForeignKey("spiritual_references.id", ondelete="RESTRICT"), primary_key=True, index=True,
    )


class StudyEntryCollection(Base):
    __tablename__ = "study_entry_collections"

    entry_id: Mapped[UUID] = mapped_column(ForeignKey("study_entries.id", ondelete="CASCADE"), primary_key=True)
    collection_id: Mapped[UUID] = mapped_column(
        ForeignKey("spiritual_collections.id", ondelete="CASCADE"), primary_key=True, index=True,
    )


class StudyGoal(Base):
    __tablename__ = "study_goals"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'paused', 'completed')", name="ck_study_goal_status"),
        CheckConstraint("frequency IN ('none', 'daily', 'weekly')", name="ck_study_goal_frequency"),
        CheckConstraint(
            "target BETWEEN 1 AND 10000 AND progress >= 0 AND progress <= target AND "
            "(status = 'completed') = (progress = target)",
            name="ck_study_goal_progress",
        ),
        CheckConstraint("target_date IS NULL OR target_date >= start_date", name="ck_study_goal_dates"),
        Index("ix_study_goals_account_date", "account_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    start_date: Mapped[date]
    target_date: Mapped[date | None]
    frequency: Mapped[str] = mapped_column(String(6))
    progress: Mapped[int]
    target: Mapped[int]
    status: Mapped[str] = mapped_column(String(9))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StudyActivity(Base):
    __tablename__ = "study_activity"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('scripture_opened', 'favorite_saved', 'journal_created', 'note_created', "
            "'question_created', 'collection_opened', 'collection_updated', 'goal_completed', 'plan_started', 'milestone_completed', 'plan_paused', 'plan_resumed', 'plan_completed', 'plan_canceled')",
            name="ck_study_activity_kind",
        ),
        Index("ix_study_activity_account_day", "account_id", "day", "occurred_at"),
    )

    account_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(24), primary_key=True)
    target_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StudyReminder(Base):
    __tablename__ = "study_reminders"
    __table_args__ = (
        CheckConstraint("frequency IN ('once', 'daily', 'weekly')", name="ck_study_reminder_frequency"),
        Index("ix_study_reminders_account_date", "account_id", "start_date", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    start_date: Mapped[date]
    at_time: Mapped[time]
    reading_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("reading_runs.id", ondelete="CASCADE"), unique=True,
    )
    frequency: Mapped[str] = mapped_column(String(6))
    enabled: Mapped[bool]


class StudyTalk(Base):
    __tablename__ = "study_talks"
    __table_args__ = (Index("ix_study_talks_account_updated", "account_id", "updated_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    talk_date: Mapped[date | None]
    thoughts: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    sources: Mapped[list[dict]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
