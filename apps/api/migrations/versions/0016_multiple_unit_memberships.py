"""Allow one live membership and request per account and unit."""
import sqlalchemy as sa
from alembic import op

revision = "0016_multiple_unit_memberships"
down_revision = "0015_friendships"
branch_labels = None
depends_on = None

TABLE = "community_unit_memberships"


def upgrade() -> None:
    for status in ("pending", "approved"):
        op.drop_index(f"uq_community_{status}_account", table_name=TABLE)
        op.create_index(
            f"uq_community_{status}_account_unit", TABLE, ["account_id", "unit_id"],
            unique=True, postgresql_where=sa.text(f"status = '{status}'"),
            sqlite_where=sa.text(f"status = '{status}'"),
        )


def downgrade() -> None:
    # Creating the previous unique indexes fails safely if multiple links now exist.
    for status in ("pending", "approved"):
        op.create_index(
            f"uq_community_{status}_account", TABLE, ["account_id"],
            unique=True, postgresql_where=sa.text(f"status = '{status}'"),
            sqlite_where=sa.text(f"status = '{status}'"),
        )
        op.drop_index(f"uq_community_{status}_account_unit", table_name=TABLE)
