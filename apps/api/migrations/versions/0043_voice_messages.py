"""Add private voice attachments to messages."""

import sqlalchemy as sa
from alembic import op

revision = "0043_voice_messages"
down_revision = "0042_post_videos"
branch_labels = None
depends_on = None
TABLE = "messaging_messages"


def upgrade():
    op.add_column(TABLE, sa.Column("audio_key", sa.String(80)))
    op.add_column(TABLE, sa.Column("audio_size", sa.Integer()))
    op.add_column(TABLE, sa.Column("audio_duration_ms", sa.Integer()))
    op.create_unique_constraint("uq_messaging_messages_audio_key", TABLE, ["audio_key"])
    op.create_check_constraint(
        "ck_messaging_message_content", TABLE,
        "(length(body) > 0 AND audio_key IS NULL AND audio_size IS NULL AND audio_duration_ms IS NULL)"
        " OR (body = '' AND audio_key IS NOT NULL AND audio_size IS NOT NULL AND audio_duration_ms IS NOT NULL"
        " AND audio_size > 0 AND audio_duration_ms BETWEEN 1 AND 120000)",
    )


def downgrade():
    # Keep the existing playback metadata until the voice objects have been removed safely.
    op.create_check_constraint("ck_messaging_text_only", TABLE, "audio_key IS NULL")
    op.drop_constraint("ck_messaging_text_only", TABLE, type_="check")
    op.drop_constraint("ck_messaging_message_content", TABLE, type_="check")
    op.drop_constraint("uq_messaging_messages_audio_key", TABLE, type_="unique")
    op.drop_column(TABLE, "audio_duration_ms")
    op.drop_column(TABLE, "audio_size")
    op.drop_column(TABLE, "audio_key")
