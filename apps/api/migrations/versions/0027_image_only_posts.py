"""Allow posts created with at least one image and without text."""
import sqlalchemy as sa
from alembic import op

revision = "0027_image_only_posts"
down_revision = "0026_community_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("social_posts", sa.Column("image_only", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.drop_constraint("ck_post_has_content", "social_posts", type_="check")
    op.create_check_constraint("ck_post_has_content", "social_posts",
                               "scripture_id IS NOT NULL OR length(body) > 0 OR image_only")


def downgrade():
    op.execute("UPDATE social_posts SET body = 'Publicación con imágenes' WHERE image_only AND body = ''")
    op.drop_constraint("ck_post_has_content", "social_posts", type_="check")
    op.create_check_constraint("ck_post_has_content", "social_posts", "scripture_id IS NOT NULL OR length(body) > 0")
    op.drop_column("social_posts", "image_only")
