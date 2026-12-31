"""Store how each profile appears in social views."""

import sqlalchemy as sa
from alembic import op

revision = "0040_profile_identity_display"
down_revision = "0039_unread_message_index"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("profiles_user_profiles") as profile:
        profile.add_column(sa.Column("identity_display", sa.String(8), nullable=False, server_default="both"))
        profile.create_check_constraint("ck_profiles_identity_display", "identity_display IN ('name', 'username', 'both')")


def downgrade():
    with op.batch_alter_table("profiles_user_profiles") as profile:
        profile.drop_constraint("ck_profiles_identity_display", type_="check")
        profile.drop_column("identity_display")
