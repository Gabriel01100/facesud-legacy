"""Record read receipts for private messages."""
import sqlalchemy as sa
from alembic import op

revision = "0028_message_read_receipts"
down_revision = "0027_image_only_posts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("messaging_messages", sa.Column("read_at", sa.DateTime(timezone=True)))
    op.create_index("ix_message_read_by_sender", "messaging_messages", ["request_id", "sender_id", "created_at", "id"],
                    postgresql_where=sa.text("read_at IS NOT NULL"))


def downgrade():
    op.drop_index("ix_message_read_by_sender", table_name="messaging_messages")
    op.drop_column("messaging_messages", "read_at")
