"""Allow collection owners to opt in to public visibility."""
import sqlalchemy as sa
from alembic import op

revision = "0029_collection_visibility"
down_revision = "0028_message_read_receipts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("spiritual_collections", sa.Column("visibility", sa.String(7), nullable=False, server_default="private"))
    op.create_check_constraint("ck_spiritual_collection_visibility", "spiritual_collections",
                               "visibility IN ('private', 'public')")
    op.create_index("ix_spiritual_public_collections", "spiritual_collections", ["name", "id"],
                    postgresql_where=sa.text("visibility = 'public'"))


def downgrade():
    op.drop_index("ix_spiritual_public_collections", table_name="spiritual_collections")
    op.drop_constraint("ck_spiritual_collection_visibility", "spiritual_collections", type_="check")
    op.drop_column("spiritual_collections", "visibility")
