"""Add the private personal study workspace."""

import sqlalchemy as sa
from alembic import op

revision = "0024_personal_study"
down_revision = "0023_spiritual_ecosystem"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "study_activity",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("target_id", sa.String(length=36), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('scripture_opened', 'favorite_saved', 'journal_created', 'note_created', 'question_created', 'collection_opened', 'collection_updated', 'goal_completed')",
            name="ck_study_activity_kind",
        ),
        sa.ForeignKeyConstraint(["account_id"], ["identity_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id", "day", "kind", "target_id"),
    )
    op.create_index(
        "ix_study_activity_account_day", "study_activity", ["account_id", "day", "occurred_at"], unique=False
    )
    op.create_table(
        "study_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("question_status", sa.String(length=8), nullable=True),
        sa.Column("conclusion", sa.Text(), nullable=False),
        sa.Column("note_reference_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(kind = 'note') = (note_reference_id IS NOT NULL) AND ((kind = 'question' AND question_status IN ('pending', 'answered') AND question_status IS NOT NULL) OR (kind <> 'question' AND question_status IS NULL AND conclusion = ''))",
            name="ck_study_entry_fields",
        ),
        sa.CheckConstraint("kind IN ('journal', 'note', 'question')", name="ck_study_entry_kind"),
        sa.ForeignKeyConstraint(["account_id"], ["identity_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["note_reference_id"], ["spiritual_references.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_study_entries_account_kind_date", "study_entries", ["account_id", "kind", "created_at", "id"], unique=False
    )
    op.create_table(
        "study_goals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("frequency", sa.String(length=6), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("target", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=9), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("frequency IN ('none', 'daily', 'weekly')", name="ck_study_goal_frequency"),
        sa.CheckConstraint("status IN ('active', 'paused', 'completed')", name="ck_study_goal_status"),
        sa.CheckConstraint(
            "target BETWEEN 1 AND 10000 AND progress >= 0 AND progress <= target AND (status = 'completed') = (progress = target)",
            name="ck_study_goal_progress",
        ),
        sa.CheckConstraint("target_date IS NULL OR target_date >= start_date", name="ck_study_goal_dates"),
        sa.ForeignKeyConstraint(["account_id"], ["identity_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_study_goals_account_date", "study_goals", ["account_id", "created_at", "id"], unique=False)
    op.create_table(
        "study_reminders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("at_time", sa.Time(), nullable=False),
        sa.Column("frequency", sa.String(length=6), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.CheckConstraint("frequency IN ('once', 'daily', 'weekly')", name="ck_study_reminder_frequency"),
        sa.ForeignKeyConstraint(["account_id"], ["identity_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_study_reminders_account_date", "study_reminders", ["account_id", "start_date", "id"], unique=False
    )
    op.create_table(
        "study_entry_collections",
        sa.Column("entry_id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["collection_id"], ["spiritual_collections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["entry_id"], ["study_entries.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("entry_id", "collection_id"),
    )
    op.create_index(
        op.f("ix_study_entry_collections_collection_id"), "study_entry_collections", ["collection_id"], unique=False
    )
    op.create_table(
        "study_entry_references",
        sa.Column("entry_id", sa.Uuid(), nullable=False),
        sa.Column("reference_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["entry_id"], ["study_entries.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reference_id"], ["spiritual_references.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("entry_id", "reference_id"),
    )
    op.create_index(
        op.f("ix_study_entry_references_reference_id"), "study_entry_references", ["reference_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_study_entry_references_reference_id"), table_name="study_entry_references")
    op.drop_table("study_entry_references")
    op.drop_index(op.f("ix_study_entry_collections_collection_id"), table_name="study_entry_collections")
    op.drop_table("study_entry_collections")
    op.drop_index("ix_study_reminders_account_date", table_name="study_reminders")
    op.drop_table("study_reminders")
    op.drop_index("ix_study_goals_account_date", table_name="study_goals")
    op.drop_table("study_goals")
    op.drop_index("ix_study_entries_account_kind_date", table_name="study_entries")
    op.drop_table("study_entries")
    op.drop_index("ix_study_activity_account_day", table_name="study_activity")
    op.drop_table("study_activity")
