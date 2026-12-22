"""Keep closed reports while allowing new safety reports for the same target."""

import sqlalchemy as sa
from alembic import op

revision = "0037_open_report_uniqueness"
down_revision = "0036_admin_panel"
branch_labels = None
depends_on = None

TABLE = "moderation_content_reports"
TARGET = ["reporter_id", "target_kind", "target_id"]


def upgrade() -> None:
    op.create_index("ix_moderation_reporter_target", TABLE, TARGET)
    op.create_index(
        "uq_moderation_open_reporter_target", TABLE, TARGET, unique=True,
        postgresql_where=sa.text("resolved_at IS NULL"),
    )
    op.drop_constraint("uq_moderation_reporter_target", TABLE, type_="unique")


def downgrade() -> None:
    # If several cases now share a target, PostgreSQL rejects the downgrade and keeps the case history.
    op.create_unique_constraint("uq_moderation_reporter_target", TABLE, TARGET)
    op.drop_index("uq_moderation_open_reporter_target", table_name=TABLE)
    op.drop_index("ix_moderation_reporter_target", table_name=TABLE)
