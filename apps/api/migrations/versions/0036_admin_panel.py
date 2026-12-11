"""Add internal administrative assignments, audit and review workflow."""

import sqlalchemy as sa
from alembic import op

revision = "0036_admin_panel"
down_revision = "0035_standalone_study_notes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "admin_assignments",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("scope", sa.String(24), nullable=False),
        sa.CheckConstraint("scope = 'platform'", name="ck_admin_platform_scope"),
        sa.CheckConstraint(
            "role IN ('administrator', 'moderator', 'support', 'verifier', 'editor', 'analyst')",
            name="ck_admin_assignment_role",
        ),
    )
    op.create_table(
        "admin_audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("resource", sa.String(24), nullable=False),
        sa.Column("resource_id", sa.Uuid()),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_admin_audit_resource", "admin_audit_events", ["resource", "resource_id", "created_at"])
    op.create_index("ix_admin_audit_recent", "admin_audit_events", ["created_at", "id"])
    op.add_column("identity_accounts", sa.Column("suspended_until", sa.DateTime(timezone=True)))
    op.add_column("identity_accounts", sa.Column("posting_restricted", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("identity_sessions", sa.Column("admin_opened_at", sa.DateTime(timezone=True)))
    op.add_column("community_unit_memberships", sa.Column("review_stage", sa.String(16)))
    op.add_column("community_unit_memberships", sa.Column("follow_up", sa.String(500)))
    op.add_column("community_unit_memberships", sa.Column("follow_up_reply", sa.String(500)))
    op.drop_constraint("ck_moderation_target_kind", "moderation_content_reports", type_="check")
    op.create_check_constraint(
        "ck_moderation_target_kind", "moderation_content_reports",
        "target_kind IN ('post', 'comment', 'account', 'image', 'sector')",
    )
    op.add_column("moderation_content_reports", sa.Column("review_stage", sa.String(16)))
    op.add_column("moderation_content_reports", sa.Column("priority", sa.String(12)))
    op.add_column("moderation_content_reports", sa.Column("assignee_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_moderation_admin_assignee", "moderation_content_reports", "identity_accounts",
        ["assignee_id"], ["id"], ondelete="SET NULL",
    )


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM admin_audit_events)
            OR EXISTS (SELECT 1 FROM admin_assignments)
            OR EXISTS (SELECT 1 FROM moderation_content_reports
                       WHERE priority IS NOT NULL OR target_kind NOT IN ('post', 'comment')) THEN
                RAISE EXCEPTION 'Preserve administrative records and sanctions before downgrading the panel';
            END IF;
        END $$;
    """)
    op.drop_constraint("fk_moderation_admin_assignee", "moderation_content_reports", type_="foreignkey")
    for name in ("assignee_id", "priority", "review_stage"):
        op.drop_column("moderation_content_reports", name)
    op.drop_constraint("ck_moderation_target_kind", "moderation_content_reports", type_="check")
    op.create_check_constraint(
        "ck_moderation_target_kind", "moderation_content_reports", "target_kind IN ('post', 'comment')",
    )
    for name in ("follow_up_reply", "follow_up", "review_stage"):
        op.drop_column("community_unit_memberships", name)
    op.drop_column("identity_sessions", "admin_opened_at")
    op.drop_column("identity_accounts", "posting_restricted")
    op.drop_column("identity_accounts", "suspended_until")
    op.drop_table("admin_audit_events")
    op.drop_table("admin_assignments")
