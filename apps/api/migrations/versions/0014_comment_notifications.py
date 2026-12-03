"""Create the inbox for comment notifications."""
import sqlalchemy as sa
from alembic import op

revision = "0014_comment_notifications"
down_revision = "0013_account_blocks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notifications_comments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("recipient_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("comment_id", sa.Uuid(), sa.ForeignKey("social_comments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("comment_id", name="uq_notification_comment"),
    )
    op.create_index(
        "ix_notification_recipient_created", "notifications_comments", ["recipient_id", "created_at", "id"]
    )


def downgrade() -> None:
    op.drop_table("notifications_comments")
