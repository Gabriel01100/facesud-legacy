"""Store private sector class topics, study talks and shared activity attendance."""

import sqlalchemy as sa
from alembic import op

revision = "0038_classes_talks"
down_revision = "0037_open_report_uniqueness"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "community_sector_class_members",
        sa.Column("sector_id", sa.Uuid(), sa.ForeignKey("community_sectors.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index("ix_community_sector_class_members_account_id", "community_sector_class_members", ["account_id"])
    op.create_table(
        "community_sector_class_topics",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("sector_id", sa.Uuid(), sa.ForeignKey("community_sectors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("class_date", sa.Date(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
    )
    op.create_index("ix_sector_class_topics_date", "community_sector_class_topics", ["sector_id", "class_date", "id"])
    op.create_index("ix_community_sector_class_topics_author_id", "community_sector_class_topics", ["author_id"])
    op.create_table(
        "study_talks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("talk_date", sa.Date()),
        sa.Column("thoughts", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_study_talks_account_updated", "study_talks", ["account_id", "updated_at", "id"])
    op.add_column("community_event_responses", sa.Column(
        "share_attendance", sa.Boolean(), nullable=False, server_default=sa.false(),
    ))


def downgrade():
    op.drop_column("community_event_responses", "share_attendance")
    op.drop_table("study_talks")
    op.drop_table("community_sector_class_topics")
    op.drop_table("community_sector_class_members")
