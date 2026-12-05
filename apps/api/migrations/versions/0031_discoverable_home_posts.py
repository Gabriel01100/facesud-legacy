"""Open existing personal posts to members and record when their audience expanded."""

import sqlalchemy as sa
from alembic import op

revision = "0031_discoverable_home_posts"
down_revision = "0030_profile_presentation"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("social_posts", sa.Column("members_since", sa.DateTime(timezone=True)))
    op.create_check_constraint("ck_post_members_scope", "social_posts", "members_since IS NULL OR unit_id IS NULL")
    op.execute(sa.text("UPDATE social_posts SET members_since = statement_timestamp() WHERE unit_id IS NULL"))
    op.create_index("ix_social_comments_author_created", "social_comments", ["author_account_id", "created_at"])
    op.create_index("ix_social_reactions_account_created", "social_reactions", ["account_id", "created_at"])


def downgrade():
    op.drop_index("ix_social_reactions_account_created", table_name="social_reactions")
    op.drop_index("ix_social_comments_author_created", table_name="social_comments")
    op.drop_constraint("ck_post_members_scope", "social_posts", type_="check")
    op.drop_column("social_posts", "members_since")
