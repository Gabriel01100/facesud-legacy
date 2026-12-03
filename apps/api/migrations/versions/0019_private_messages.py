"""Persist messages sent in consented conversations."""
import sqlalchemy as sa
from alembic import op

revision = "0019_private_messages"
down_revision = "0018_personal_posts_unit_names"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "messaging_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("request_id", sa.Uuid(), sa.ForeignKey("messaging_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_message_request_created", "messaging_messages", ["request_id", "created_at", "id"])


def downgrade() -> None:
    op.drop_table("messaging_messages")
