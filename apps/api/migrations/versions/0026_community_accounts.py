"""Add account administration and community sectors."""
import sqlalchemy as sa
from alembic import op

revision = "0026_community_accounts"
down_revision = "0025_reading_plans"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "identity_administration_actions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("actor_id", sa.Uuid, nullable=False),
        sa.Column("target_id", sa.Uuid, nullable=False),
        sa.Column("action", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("action IN ('suspend', 'reactivate', 'delete')", name="ck_identity_admin_action"),
    )
    op.create_index("ix_identity_administration_actions_actor_id", "identity_administration_actions", ["actor_id"])
    op.create_index("ix_identity_administration_actions_target_id", "identity_administration_actions", ["target_id"])
    op.create_table(
        "media_account_deletions",
        sa.Column("storage_key", sa.String(80), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "community_sectors",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("unit_id", sa.Uuid, sa.ForeignKey("community_organization_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("name_key", sa.Text, nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.UniqueConstraint("unit_id", "name_key", name="uq_community_sector_name"),
        sa.UniqueConstraint("id", "unit_id", name="uq_community_sector_scope"),
    )
    op.add_column("social_posts", sa.Column("sector_id", sa.Uuid))
    op.add_column("community_events", sa.Column("sector_id", sa.Uuid))
    for table, name in (("social_posts", "fk_social_posts_sector"), ("community_events", "fk_community_events_sector")):
        op.create_foreign_key(name, table, "community_sectors", ["sector_id", "unit_id"], ["id", "unit_id"], ondelete="RESTRICT")
    op.create_check_constraint("ck_social_posts_sector_unit", "social_posts", "sector_id IS NULL OR unit_id IS NOT NULL")
    op.create_index("ix_social_posts_sector_created", "social_posts", ["sector_id", "created_at", "id"])
    op.create_index("ix_community_events_sector_start", "community_events", ["sector_id", "starts_at"])


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM media_account_deletions) THEN
                RAISE EXCEPTION 'Drain the account media deletion queue before downgrading';
            END IF;
        END $$;
    """)
    # Keep suspended accounts disabled on the older application.
    op.execute("UPDATE identity_accounts SET status = 'DISABLED' WHERE status = 'SUSPENDED'")
    op.drop_index("ix_community_events_sector_start", table_name="community_events")
    op.drop_index("ix_social_posts_sector_created", table_name="social_posts")
    op.drop_constraint("ck_social_posts_sector_unit", "social_posts", type_="check")
    for table, name in (("social_posts", "fk_social_posts_sector"), ("community_events", "fk_community_events_sector")):
        op.drop_constraint(name, table, type_="foreignkey")
        op.drop_column(table, "sector_id")
    op.drop_table("community_sectors")
    op.drop_table("media_account_deletions")
    op.drop_table("identity_administration_actions")
