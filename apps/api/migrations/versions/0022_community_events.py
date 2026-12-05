"""Add community events and per-account response preferences."""
import sqlalchemy as sa
from alembic import op

revision = "0022_community_events"
down_revision = "0021_profile_details"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "community_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("unit_id", sa.Uuid(), sa.ForeignKey("community_organization_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("event_type", sa.String(60), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("presiding_authority", sa.String(120), nullable=False),
    )
    op.create_index("ix_community_events_unit_start", "community_events", ["unit_id", "starts_at"])
    op.create_table(
        "community_event_responses",
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("community_events.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("attendance", sa.String(8)),
        sa.Column("reminder_enabled", sa.Boolean(), nullable=False),
        sa.CheckConstraint("attendance IN ('accepted', 'declined')", name="ck_event_response_attendance"),
    )
    op.create_index("ix_community_event_responses_account_id", "community_event_responses", ["account_id"])


def downgrade() -> None:
    op.drop_table("community_event_responses")
    op.drop_table("community_events")
