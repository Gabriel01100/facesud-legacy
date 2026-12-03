"""Add a private birth date to accounts without guessing existing users' ages."""
import sqlalchemy as sa
from alembic import op

revision = "0020_private_birth_date"
down_revision = "0019_private_messages"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("identity_accounts", sa.Column("birth_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("identity_accounts", "birth_date")
