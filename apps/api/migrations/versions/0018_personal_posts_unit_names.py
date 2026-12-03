"""Separate personal posts and reserve names for community units."""
import unicodedata

import sqlalchemy as sa
from alembic import op

revision = "0018_personal_posts_unit_names"
down_revision = "0017_message_requests"
branch_labels = None
depends_on = None

UNIT_TABLE = "community_organization_units"


def upgrade() -> None:
    op.alter_column("social_posts", "unit_id", nullable=True)
    op.alter_column("moderation_content_reports", "unit_id", nullable=True)
    op.add_column(UNIT_TABLE, sa.Column("name_key", sa.Text()))
    units = sa.table(
        UNIT_TABLE, sa.column("id", sa.Uuid()), sa.column("unit_type"), sa.column("name"),
        sa.column("created_at"), sa.column("name_key", sa.Text()),
    )
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(units.c.id, units.c.unit_type, units.c.name).order_by(units.c.created_at, units.c.id)
    ).all()
    seen = set()
    for unit_id, kind, name in rows:
        key = " ".join(unicodedata.normalize("NFKC", name).casefold().split())
        if (kind, key) not in seen:
            connection.execute(units.update().where(units.c.id == unit_id).values(name_key=key))
            seen.add((kind, key))
    op.create_index("uq_community_unit_name", UNIT_TABLE, ["unit_type", "name_key"], unique=True)


def downgrade() -> None:
    # This fails safely if personal posts or their reports still exist.
    op.alter_column("social_posts", "unit_id", nullable=False)
    op.alter_column("moderation_content_reports", "unit_id", nullable=False)
    op.drop_index("uq_community_unit_name", table_name=UNIT_TABLE)
    op.drop_column(UNIT_TABLE, "name_key")
