"""Add user-controlled account blocks."""
import sqlalchemy as sa
from alembic import op

revision = "0013_account_blocks"
down_revision = "0012_content_moderation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "safety_account_blocks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("blocked_id", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("owner_id", "blocked_id", name="uq_safety_block_pair"),
        sa.CheckConstraint("owner_id <> blocked_id", name="ck_safety_block_other_account"),
    )
    op.create_index("ix_safety_block_incoming", "safety_account_blocks", ["blocked_id", "owner_id"])


def downgrade() -> None:
    op.drop_table("safety_account_blocks")
