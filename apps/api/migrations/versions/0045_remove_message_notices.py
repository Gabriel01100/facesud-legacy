"""Remove the separate read state for message notifications."""

import sqlalchemy as sa
from alembic import op

revision = "0045_remove_message_notices"
down_revision = "0044_community_alerts"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_column("messaging_messages", "notice_read_at")


def downgrade():
    op.add_column("messaging_messages", sa.Column("notice_read_at", sa.DateTime(timezone=True)))
