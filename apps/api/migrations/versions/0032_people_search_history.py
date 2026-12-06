"""Store each account's five recent people searches."""

import sqlalchemy as sa
from alembic import op

revision = "0032_people_search_history"
down_revision = "0031_discoverable_home_posts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profiles_people_search_history",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("terms", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("profiles_people_search_history")
