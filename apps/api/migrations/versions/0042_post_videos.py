"""Permit a single private video attachment per post."""

import sqlalchemy as sa
from alembic import op

revision = "0042_post_videos"
down_revision = "0041_custom_scripture_references"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("media_assets") as media:
        media.drop_constraint("ck_media_assets_supported_purpose", type_="check")
        media.create_check_constraint("ck_media_assets_supported_purpose", "purpose IN ('post_image', 'post_video')")
        media.create_index("uq_media_assets_post_video", ["post_id"], unique=True,
                           postgresql_where=sa.text("purpose = 'post_video'"),
                           sqlite_where=sa.text("purpose = 'post_video'"))


def downgrade():
    # Refuse to remove support if there are saved videos. Downgrading must preserve media.
    with op.batch_alter_table("media_assets") as media:
        media.drop_index("uq_media_assets_post_video")
        media.drop_constraint("ck_media_assets_supported_purpose", type_="check")
        media.create_check_constraint("ck_media_assets_supported_purpose", "purpose = 'post_image'")
