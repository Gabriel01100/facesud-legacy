"""Store community posting preferences and new activity notices."""

import sqlalchemy as sa
from alembic import op

revision = "0044_community_alerts"
down_revision = "0043_voice_messages"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "community_post_preferences",
        sa.Column("unit_id", sa.Uuid(), sa.ForeignKey("community_organization_units.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_community_post_preferences_account_id", "community_post_preferences", ["account_id"])
    op.create_table(
        "notifications_posts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("recipient_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("post_id", sa.Uuid(), sa.ForeignKey("social_posts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reaction_id", sa.Uuid(), sa.ForeignKey("social_reactions.id", ondelete="CASCADE"), unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_post_notice_recipient_created", "notifications_posts", ["recipient_id", "created_at", "id"])
    op.create_index("ix_notifications_posts_post_id", "notifications_posts", ["post_id"])
    op.add_column("messaging_messages", sa.Column("notice_read_at", sa.DateTime(timezone=True)))


def downgrade():
    op.execute("DELETE FROM notifications_requests WHERE kind IN ('community_rejected', 'community_needs_info')")
    op.drop_column("messaging_messages", "notice_read_at")
    op.drop_table("notifications_posts")
    op.drop_table("community_post_preferences")
