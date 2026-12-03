"""Add content reports and review visibility.

Revision ID: 0012_content_moderation
Revises: 0011_profile_avatars
"""
import sqlalchemy as sa
from alembic import op

revision = "0012_content_moderation"
down_revision = "0011_profile_avatars"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("social_posts", "social_comments"):
        op.add_column(table, sa.Column("hidden_at", sa.DateTime(timezone=True)))
    op.create_table(
        "moderation_content_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("unit_id", sa.Uuid(), sa.ForeignKey("community_organization_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reporter_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="SET NULL")),
        sa.Column("target_kind", sa.String(8), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(24), nullable=False),
        sa.Column("note", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("decision", sa.String(8)),
        sa.Column("resolution_note", sa.String(500)),
        sa.Column("resolver_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="SET NULL")),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("reporter_id", "target_kind", "target_id", name="uq_moderation_reporter_target"),
        sa.CheckConstraint("target_kind IN ('post', 'comment')", name="ck_moderation_target_kind"),
        sa.CheckConstraint(
            "(decision IS NULL AND resolved_at IS NULL AND resolution_note IS NULL AND resolver_id IS NULL)"
            " OR (decision IN ('dismiss', 'hide') AND decision IS NOT NULL"
            " AND resolved_at IS NOT NULL AND resolution_note IS NOT NULL)",
            name="ck_moderation_resolution",
        ),
    )
    op.create_index(
        "ix_moderation_unit_queue", "moderation_content_reports", ["unit_id", "resolved_at", "created_at", "id"]
    )


def downgrade() -> None:
    op.drop_table("moderation_content_reports")
    for table in ("social_posts", "social_comments"):
        op.drop_column(table, "hidden_at")
