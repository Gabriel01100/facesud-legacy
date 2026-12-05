from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ReadingPlan(Base):
    __tablename__ = "reading_plans"
    __table_args__ = (
        CheckConstraint(
            "(owner_id IS NOT NULL AND category = 'personal' AND source_url IS NULL) OR "
            "(owner_id IS NULL AND category = 'facesud' AND source_url IS NULL) OR "
            "(owner_id IS NULL AND category = 'official' AND source_url IS NOT NULL)",
            name="ck_reading_plan_origin",
        ),
        CheckConstraint("estimated_days BETWEEN 1 AND 3650", name="ck_reading_plan_duration"),
        CheckConstraint("weekdays_mask BETWEEN 0 AND 127 AND (frequency = 'weekdays') = (weekdays_mask > 0)",
                        name="ck_reading_plan_weekdays"),
        CheckConstraint("frequency IN ('daily', 'weekly', 'weekdays', 'custom')", name="ck_reading_plan_frequency"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID | None] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(8))
    source_url: Mapped[str | None] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    objective: Mapped[str] = mapped_column(String(300))
    estimated_days: Mapped[int]
    preferred_start: Mapped[date | None]
    frequency: Mapped[str] = mapped_column(String(8))
    weekdays_mask: Mapped[int]
    milestones: Mapped[list["ReadingMilestone"]] = relationship(
        order_by="ReadingMilestone.position", cascade="all, delete-orphan", lazy="selectin",
    )


class ReadingMilestone(Base):
    __tablename__ = "reading_milestones"
    __table_args__ = (
        UniqueConstraint("plan_id", "position", name="uq_reading_milestone_position"),
        CheckConstraint("position > 0 AND day_offset BETWEEN 0 AND 3650", name="ck_reading_milestone_position"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("reading_plans.id", ondelete="CASCADE"))
    position: Mapped[int]
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    day_offset: Mapped[int]
    references: Mapped[list["ReadingMilestoneReference"]] = relationship(
        order_by="ReadingMilestoneReference.reference_id", cascade="all, delete-orphan", lazy="selectin",
    )


class ReadingMilestoneReference(Base):
    __tablename__ = "reading_milestone_references"

    milestone_id: Mapped[UUID] = mapped_column(ForeignKey("reading_milestones.id", ondelete="CASCADE"), primary_key=True)
    reference_id: Mapped[int] = mapped_column(ForeignKey("spiritual_references.id", ondelete="RESTRICT"), primary_key=True)


class ReadingRun(Base):
    __tablename__ = "reading_runs"
    __table_args__ = (
        Index("uq_reading_open_run", "account_id", "plan_id", unique=True,
              postgresql_where=text("status IN ('active', 'paused')"),
              sqlite_where=text("status IN ('active', 'paused')")),
        Index("ix_reading_runs_plan", "plan_id"),
        Index("ix_reading_run_account_created", "account_id", "created_at", "id"),
        CheckConstraint("status IN ('active', 'paused', 'completed', 'canceled')", name="ck_reading_run_status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("reading_plans.id", ondelete="CASCADE"))
    goal_id: Mapped[UUID | None] = mapped_column(ForeignKey("study_goals.id", ondelete="SET NULL"), unique=True)
    restart_of: Mapped[UUID | None] = mapped_column(ForeignKey("reading_runs.id", ondelete="SET NULL"), unique=True)
    status: Mapped[str] = mapped_column(String(9))
    start_date: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    plan: Mapped[ReadingPlan] = relationship(lazy="joined")
    steps: Mapped[list["ReadingStep"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin",
    )


class ReadingStep(Base):
    __tablename__ = "reading_steps"
    __table_args__ = (
        UniqueConstraint("run_id", "milestone_id", name="uq_reading_step"),
        Index("ix_reading_step_run_schedule", "run_id", "scheduled_date"),
        CheckConstraint("status IN ('pending', 'in_progress', 'completed')", name="ck_reading_step_status"),
        CheckConstraint("(status = 'completed') = (completed_at IS NOT NULL)", name="ck_reading_step_completed"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("reading_runs.id", ondelete="CASCADE"))
    milestone_id: Mapped[UUID] = mapped_column(ForeignKey("reading_milestones.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(11))
    scheduled_date: Mapped[date]
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str] = mapped_column(Text)
    milestone: Mapped[ReadingMilestone] = relationship(lazy="joined")
    studied: Mapped[list["ReadingStudiedReference"]] = relationship(
        order_by="ReadingStudiedReference.reference_id", cascade="all, delete-orphan", lazy="selectin",
    )


class ReadingStudiedReference(Base):
    __tablename__ = "reading_studied_references"

    step_id: Mapped[UUID] = mapped_column(ForeignKey("reading_steps.id", ondelete="CASCADE"), primary_key=True)
    reference_id: Mapped[int] = mapped_column(ForeignKey("spiritual_references.id", ondelete="RESTRICT"), primary_key=True)
