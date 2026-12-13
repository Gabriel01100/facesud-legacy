"""Add notifications for community, messaging and friendship requests."""

import sqlalchemy as sa
from alembic import op

revision = "0034_request_notifications"
down_revision = "0033_registration_invites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notifications_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("recipient_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("membership_id", sa.Uuid(), sa.ForeignKey("community_unit_memberships.id", ondelete="CASCADE")),
        sa.Column("message_request_id", sa.Uuid(), sa.ForeignKey("messaging_requests.id", ondelete="CASCADE")),
        sa.Column("friendship_id", sa.Uuid(), sa.ForeignKey("friends_connections.id", ondelete="CASCADE")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_request_notice_recipient_created", "notifications_requests", ["recipient_id", "created_at", "id"])
    for column in ("membership_id", "message_request_id", "friendship_id"):
        op.create_index(f"ix_notifications_requests_{column}", "notifications_requests", [column])


def downgrade() -> None:
    op.drop_table("notifications_requests")
