"""Allow private study notes without a linked scripture."""

from alembic import op

revision = "0035_standalone_study_notes"
down_revision = "0034_request_notifications"
branch_labels = None
depends_on = None

QUESTION_FIELDS = (
    "((kind = 'question' AND question_status IN ('pending', 'answered') AND question_status IS NOT NULL) OR "
    "(kind <> 'question' AND question_status IS NULL AND conclusion = ''))"
)


def _replace_constraint(note_rule: str) -> None:
    op.drop_constraint("ck_study_entry_fields", "study_entries", type_="check")
    op.create_check_constraint("ck_study_entry_fields", "study_entries", f"{note_rule} AND {QUESTION_FIELDS}")


def upgrade() -> None:
    _replace_constraint("(kind = 'note' OR note_reference_id IS NULL)")


def downgrade() -> None:
    # PostgreSQL refuses the old constraint if standalone notes still exist, preserving their data.
    _replace_constraint("(kind = 'note') = (note_reference_id IS NOT NULL)")
