"""Add single-use pilot registration invitations."""

import sqlalchemy as sa
from alembic import op

revision = "0033_registration_invites"
down_revision = "0032_people_search_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "identity_registration_invites",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("issued_by", sa.Uuid(), sa.ForeignKey("identity_accounts.id", ondelete="SET NULL")),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("token_hash", name="uq_identity_registration_invite_hash"),
    )


def downgrade() -> None:
    op.drop_table("identity_registration_invites")
