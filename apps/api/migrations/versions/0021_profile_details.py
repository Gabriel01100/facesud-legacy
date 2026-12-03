"""Store optional calling and mission plus a default member label."""
import sqlalchemy as sa
from alembic import op

revision = "0021_profile_details"
down_revision = "0020_private_birth_date"
branch_labels = None
depends_on = None

TABLE = "profiles_user_profiles"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("calling", sa.String(100)))
    op.add_column(TABLE, sa.Column("member_label", sa.String(16), nullable=False, server_default="member"))
    op.add_column(TABLE, sa.Column("mission_place", sa.String(120)))
    op.add_column(TABLE, sa.Column("mission_start", sa.Date()))
    op.add_column(TABLE, sa.Column("mission_end", sa.Date()))
    op.create_check_constraint(
        "ck_profiles_member_label", TABLE, "member_label IN ('member', 'young_man', 'jas', 'mas')"
    )
    op.create_check_constraint(
        "ck_profiles_mission_dates", TABLE,
        "(mission_place IS NULL AND mission_start IS NULL AND mission_end IS NULL) OR "
        "(mission_place IS NOT NULL AND mission_start IS NOT NULL AND mission_end IS NOT NULL "
        "AND mission_start <= mission_end)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_profiles_mission_dates", TABLE, type_="check")
    op.drop_constraint("ck_profiles_member_label", TABLE, type_="check")
    for column in ("mission_end", "mission_start", "mission_place", "member_label", "calling"):
        op.drop_column(TABLE, column)
