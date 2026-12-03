"""Persist consent requests for private messages."""
import sqlalchemy as sa
from alembic import op

revision = "0017_message_requests"
down_revision = "0016_multiple_unit_memberships"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "messaging_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_low", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_high", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("account_low", "account_high", name="uq_message_request_pair"),
        sa.CheckConstraint("account_low < account_high", name="ck_message_request_order"),
        sa.CheckConstraint("sender_id IN (account_low, account_high)", name="ck_message_request_sender"),
    )
    op.create_index("ix_message_request_account_high", "messaging_requests", ["account_high"])


def downgrade() -> None:
    op.drop_table("messaging_requests")
