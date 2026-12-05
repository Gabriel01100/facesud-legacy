"""Store optional profile presentation fields with private visibility."""
import sqlalchemy as sa
from alembic import op

revision = "0030_profile_presentation"
down_revision = "0029_collection_visibility"
branch_labels = None
depends_on = None

TABLE = "profiles_user_profiles"
CHECKS = {
    "ck_profile_member_activity": "member_activity IN ('active', 'inactive')",
    "ck_profile_presentation_age": "presentation_age BETWEEN 12 AND 120",
    "ck_profile_marital_status": "marital_status IN ('married', 'single', 'widowed', 'divorced')",
    "ck_profile_presentation_visibility": "presentation_visibility IN ('private', 'friends')",
}


def upgrade():
    op.add_column(TABLE, sa.Column("member_activity", sa.String(8)))
    op.add_column(TABLE, sa.Column("presentation_age", sa.Integer()))
    op.add_column(TABLE, sa.Column("temple_recommend", sa.Boolean()))
    op.add_column(TABLE, sa.Column("marital_status", sa.String(8)))
    op.add_column(TABLE, sa.Column("presentation_visibility", sa.String(7), nullable=False, server_default="private"))
    for name, expression in CHECKS.items():
        op.create_check_constraint(name, TABLE, expression)


def downgrade():
    for name in CHECKS:
        op.drop_constraint(name, TABLE, type_="check")
    for field in ("presentation_visibility", "marital_status", "temple_recommend", "presentation_age", "member_activity"):
        op.drop_column(TABLE, field)
