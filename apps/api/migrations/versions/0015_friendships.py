"""Add bilateral friendship requests."""
import sqlalchemy as sa
from alembic import op

revision = "0015_friendships"
down_revision = "0014_comment_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "friends_connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_low", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_high", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requester_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("account_low", "account_high", name="uq_friends_pair"),
        sa.CheckConstraint("account_low < account_high", name="ck_friends_ordered_pair"),
        sa.CheckConstraint("requester_id IN (account_low, account_high)", name="ck_friends_requester"),
    )
    op.create_index("ix_friends_account_high", "friends_connections", ["account_high"])


def downgrade() -> None:
    op.drop_table("friends_connections")
