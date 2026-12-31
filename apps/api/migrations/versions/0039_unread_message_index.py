"""Index unread messages for the workspace activity summary."""

import sqlalchemy as sa
from alembic import op

revision = "0039_unread_message_index"
down_revision = "0038_classes_talks"
branch_labels = None
depends_on = None


def upgrade():
    unread = sa.text("read_at IS NULL")
    op.create_index(
        "ix_message_unread_by_request", "messaging_messages", ["request_id", "sender_id"],
        postgresql_where=unread, sqlite_where=unread,
    )


def downgrade():
    op.drop_index("ix_message_unread_by_request", table_name="messaging_messages")
