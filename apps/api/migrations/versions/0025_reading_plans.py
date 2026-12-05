"""Add private reading attempts and FaceSud reading plans."""

from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op

revision = "0025_reading_plans"
down_revision = "0024_personal_study"
branch_labels = None
depends_on = None

ORIGINAL_ACTIVITY = (
    "'scripture_opened', 'favorite_saved', 'journal_created', 'note_created', "
    "'question_created', 'collection_opened', 'collection_updated', 'goal_completed'"
)
READING_ACTIVITY = (
    "'plan_started', 'milestone_completed', 'plan_paused', 'plan_resumed', 'plan_completed', 'plan_canceled'"
)

# FaceSud editorial selections using IDs from the initial Spanish scripture catalog.
CATALOG = (
    (
        "fe-en-la-vida-diaria",
        "Fe en la vida diaria",
        "Tres lecturas breves sobre la confianza, las decisiones y la perseverancia.",
        "Elegir una forma personal de poner en práctica lo estudiado.",
        (("Confianza", (1, 6)), ("Decisiones", (3,)), ("Perseverancia", (9,))),
    ),
    (
        "ensenanzas-de-jesucristo",
        "Enseñanzas de Jesucristo",
        "Tres lecturas breves en Mateo y Juan.",
        "Identificar una enseñanza para estudiar y aplicar esta semana.",
        (("Ser una luz", (2,)), ("El camino", (11,)), ("La paz", (7,))),
    ),
)


def _seed():
    plans = sa.table(
        "reading_plans",
        sa.column("id", sa.Uuid),
        sa.column("category", sa.String),
        sa.column("title", sa.String),
        sa.column("description", sa.Text),
        sa.column("objective", sa.String),
        sa.column("estimated_days", sa.Integer),
        sa.column("frequency", sa.String),
        sa.column("weekdays_mask", sa.Integer),
    )
    milestones = sa.table(
        "reading_milestones",
        sa.column("id", sa.Uuid),
        sa.column("plan_id", sa.Uuid),
        sa.column("position", sa.Integer),
        sa.column("title", sa.String),
        sa.column("description", sa.Text),
        sa.column("day_offset", sa.Integer),
    )
    refs = sa.table(
        "reading_milestone_references", sa.column("milestone_id", sa.Uuid), sa.column("reference_id", sa.Integer)
    )
    for slug, title, description, objective, steps in CATALOG:
        plan_id = uuid5(NAMESPACE_URL, f"facesud:reading:{slug}")
        op.bulk_insert(
            plans,
            [
                dict(
                    id=plan_id,
                    category="facesud",
                    title=title,
                    description=description,
                    objective=objective,
                    estimated_days=len(steps),
                    frequency="daily",
                    weekdays_mask=0,
                )
            ],
        )
        for position, (name, reference_ids) in enumerate(steps, 1):
            milestone_id = uuid5(plan_id, str(position))
            op.bulk_insert(
                milestones,
                [
                    dict(
                        id=milestone_id,
                        plan_id=plan_id,
                        position=position,
                        title=name,
                        description="",
                        day_offset=position - 1,
                    )
                ],
            )
            op.bulk_insert(refs, [dict(milestone_id=milestone_id, reference_id=ref) for ref in reference_ids])


def upgrade() -> None:
    op.create_table(
        "reading_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("category", sa.String(length=8), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("objective", sa.String(length=300), nullable=False),
        sa.Column("estimated_days", sa.Integer(), nullable=False),
        sa.Column("preferred_start", sa.Date(), nullable=True),
        sa.Column("frequency", sa.String(length=8), nullable=False),
        sa.Column("weekdays_mask", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(owner_id IS NOT NULL AND category = 'personal' AND source_url IS NULL) OR (owner_id IS NULL AND category = 'facesud' AND source_url IS NULL) OR (owner_id IS NULL AND category = 'official' AND source_url IS NOT NULL)",
            name="ck_reading_plan_origin",
        ),
        sa.CheckConstraint("frequency IN ('daily', 'weekly', 'weekdays', 'custom')", name="ck_reading_plan_frequency"),
        sa.CheckConstraint(
            "weekdays_mask BETWEEN 0 AND 127 AND (frequency = 'weekdays') = (weekdays_mask > 0)",
            name="ck_reading_plan_weekdays",
        ),
        sa.CheckConstraint("estimated_days BETWEEN 1 AND 3650", name="ck_reading_plan_duration"),
        sa.ForeignKeyConstraint(["owner_id"], ["identity_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_reading_plans_owner_id"), "reading_plans", ["owner_id"], unique=False)
    op.create_table(
        "reading_milestones",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("day_offset", sa.Integer(), nullable=False),
        sa.CheckConstraint("position > 0 AND day_offset BETWEEN 0 AND 3650", name="ck_reading_milestone_position"),
        sa.ForeignKeyConstraint(["plan_id"], ["reading_plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("plan_id", "position", name="uq_reading_milestone_position"),
    )
    op.create_table(
        "reading_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("goal_id", sa.Uuid(), nullable=True),
        sa.Column("restart_of", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=9), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('active', 'paused', 'completed', 'canceled')", name="ck_reading_run_status"),
        sa.ForeignKeyConstraint(["account_id"], ["identity_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["goal_id"], ["study_goals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["plan_id"], ["reading_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["restart_of"], ["reading_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("goal_id"),
        sa.UniqueConstraint("restart_of"),
    )
    op.create_index("ix_reading_run_account_created", "reading_runs", ["account_id", "created_at", "id"], unique=False)
    op.create_index("ix_reading_runs_plan", "reading_runs", ["plan_id"], unique=False)
    op.create_index(
        "uq_reading_open_run",
        "reading_runs",
        ["account_id", "plan_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('active', 'paused')"),
        sqlite_where=sa.text("status IN ('active', 'paused')"),
    )
    op.create_table(
        "reading_milestone_references",
        sa.Column("milestone_id", sa.Uuid(), nullable=False),
        sa.Column("reference_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["milestone_id"], ["reading_milestones.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reference_id"], ["spiritual_references.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("milestone_id", "reference_id"),
    )
    op.create_table(
        "reading_steps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("milestone_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=11), nullable=False),
        sa.Column("scheduled_date", sa.Date(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.CheckConstraint("(status = 'completed') = (completed_at IS NOT NULL)", name="ck_reading_step_completed"),
        sa.CheckConstraint("status IN ('pending', 'in_progress', 'completed')", name="ck_reading_step_status"),
        sa.ForeignKeyConstraint(["milestone_id"], ["reading_milestones.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["reading_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "milestone_id", name="uq_reading_step"),
    )
    op.create_index("ix_reading_step_run_schedule", "reading_steps", ["run_id", "scheduled_date"], unique=False)
    op.create_table(
        "reading_studied_references",
        sa.Column("step_id", sa.Uuid(), nullable=False),
        sa.Column("reference_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["reference_id"], ["spiritual_references.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["step_id"], ["reading_steps.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("step_id", "reference_id"),
    )
    op.add_column("study_reminders", sa.Column("reading_run_id", sa.Uuid))
    op.create_foreign_key(
        "fk_study_reminders_reading_run",
        "study_reminders",
        "reading_runs",
        ["reading_run_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint("uq_study_reminders_reading_run", "study_reminders", ["reading_run_id"])
    op.drop_constraint("ck_study_activity_kind", "study_activity", type_="check")
    op.create_check_constraint(
        "ck_study_activity_kind", "study_activity", f"kind IN ({ORIGINAL_ACTIVITY}, {READING_ACTIVITY})"
    )
    _seed()


def downgrade() -> None:
    op.execute(f"DELETE FROM study_activity WHERE kind IN ({READING_ACTIVITY})")
    op.drop_constraint("ck_study_activity_kind", "study_activity", type_="check")
    op.create_check_constraint("ck_study_activity_kind", "study_activity", f"kind IN ({ORIGINAL_ACTIVITY})")
    op.execute("DELETE FROM study_reminders WHERE reading_run_id IS NOT NULL")
    op.drop_constraint("uq_study_reminders_reading_run", "study_reminders", type_="unique")
    op.drop_constraint("fk_study_reminders_reading_run", "study_reminders", type_="foreignkey")
    op.drop_column("study_reminders", "reading_run_id")
    op.drop_table("reading_studied_references")
    op.drop_index("ix_reading_step_run_schedule", table_name="reading_steps")
    op.drop_table("reading_steps")
    op.drop_table("reading_milestone_references")
    op.drop_index(
        "uq_reading_open_run",
        table_name="reading_runs",
        postgresql_where=sa.text("status IN ('active', 'paused')"),
        sqlite_where=sa.text("status IN ('active', 'paused')"),
    )
    op.drop_index("ix_reading_runs_plan", table_name="reading_runs")
    op.drop_index("ix_reading_run_account_created", table_name="reading_runs")
    op.drop_table("reading_runs")
    op.drop_table("reading_milestones")
    op.drop_index(op.f("ix_reading_plans_owner_id"), table_name="reading_plans")
    op.drop_table("reading_plans")
