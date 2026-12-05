"""Add a reference-only devotional catalog, private libraries and post attachments."""
import sqlalchemy as sa
from alembic import op

revision = "0023_spiritual_ecosystem"
down_revision = "0022_community_events"
branch_labels = None
depends_on = None

# The initial catalog contains references and official routes only.
CATALOG = (
    (1, "old_testament", "Salmos", "ot/ps/23", 23, 1, 4),
    (2, "new_testament", "Mateo", "nt/matt/5", 5, 14, 16),
    (3, "book_of_mormon", "1 Nefi", "bofm/1-ne/3", 3, 7, None),
    (4, "doctrine_covenants", "Doctrina y Convenios", "dc-testament/dc/4", 4, 1, 4),
    (5, "pearl_great_price", "Moisés", "pgp/moses/1", 1, 39, None),
    (6, "old_testament", "Isaías", "ot/isa/40", 40, 28, 31),
    (7, "new_testament", "Juan", "nt/john/14", 14, 27, None),
    (8, "book_of_mormon", "Moroni", "bofm/moro/10", 10, 3, 5),
    (9, "doctrine_covenants", "Doctrina y Convenios", "dc-testament/dc/121", 121, 7, 9),
    (10, "pearl_great_price", "Artículos de Fe", "pgp/a-of-f/1", 1, 13, None),
    (11, "new_testament", "Juan", "nt/john/14", 14, 6, None),
)


def upgrade():
    refs = op.create_table(
        "spiritual_references",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("work", sa.String(24), nullable=False),
        sa.Column("book", sa.String(80), nullable=False),
        sa.Column("chapter", sa.Integer, nullable=False),
        sa.Column("verse_start", sa.Integer, nullable=False),
        sa.Column("verse_end", sa.Integer),
        sa.Column("path", sa.String(100), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("language", sa.String(3), nullable=False),
        sa.CheckConstraint("chapter > 0 AND verse_start > 0 AND (verse_end IS NULL OR verse_end > verse_start)",
                           name="ck_spiritual_passage"),
        sa.UniqueConstraint("path", "language", "verse_start", name="uq_spiritual_passage"),
    )
    op.bulk_insert(refs, [
        dict(id=key, work=work, book=book, path=path, chapter=chapter, verse_start=first, verse_end=last,
             source="gospel_library", language="spa")
        for key, work, book, path, chapter, first, last in CATALOG
    ])
    op.create_table(
        "spiritual_daily_scriptures",
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("reference_id", sa.Integer, sa.ForeignKey("spiritual_references.id", ondelete="RESTRICT"), nullable=False),
    )
    op.create_table(
        "spiritual_favorites",
        sa.Column("account_id", sa.Uuid, sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("reference_id", sa.Integer, sa.ForeignKey("spiritual_references.id", ondelete="RESTRICT"), primary_key=True),
    )
    op.create_table(
        "spiritual_collections",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("account_id", sa.Uuid, sa.ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
    )
    op.create_index("ix_spiritual_collections_account_id", "spiritual_collections", ["account_id"])
    op.create_table(
        "spiritual_collection_items",
        sa.Column("collection_id", sa.Uuid, sa.ForeignKey("spiritual_collections.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("reference_id", sa.Integer, sa.ForeignKey("spiritual_references.id", ondelete="RESTRICT"), primary_key=True),
    )
    op.add_column("social_posts", sa.Column("scripture_id", sa.Integer))
    op.create_foreign_key("fk_post_scripture", "social_posts", "spiritual_references",
                          ["scripture_id"], ["id"], ondelete="RESTRICT")
    op.create_check_constraint("ck_post_scripture_personal", "social_posts", "scripture_id IS NULL OR unit_id IS NULL")
    op.create_check_constraint("ck_post_has_content", "social_posts", "scripture_id IS NOT NULL OR length(body) > 0")


def downgrade():
    # Keep posts and their interactions when removing structured attachments.
    op.execute("""
        UPDATE social_posts SET body = r.book || ' ' || r.chapter || ':' || r.verse_start
            || COALESCE('–' || r.verse_end, '')
        FROM spiritual_references AS r
        WHERE scripture_id = r.id AND body = ''
    """)
    op.drop_constraint("ck_post_has_content", "social_posts", type_="check")
    op.drop_constraint("ck_post_scripture_personal", "social_posts", type_="check")
    op.drop_constraint("fk_post_scripture", "social_posts", type_="foreignkey")
    op.drop_column("social_posts", "scripture_id")
    op.drop_table("spiritual_collection_items")
    op.drop_table("spiritual_collections")
    op.drop_table("spiritual_favorites")
    op.drop_table("spiritual_daily_scriptures")
    op.drop_table("spiritual_references")
