from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql.elements import ColumnElement

from app.models.account_block import AccountBlock


def accounts_can_interact(
    viewer_id: UUID | ColumnElement[UUID],
    other_id: InstrumentedAttribute[UUID] | ColumnElement[UUID],
):
    """SQL predicate for surfaces that return interactions between accounts."""
    return ~select(AccountBlock.id).where(
        or_(
            and_(AccountBlock.owner_id == viewer_id, AccountBlock.blocked_id == other_id),
            and_(AccountBlock.blocked_id == viewer_id, AccountBlock.owner_id == other_id),
        )
    ).correlate_except(AccountBlock).exists()


def blocked_account_ids(viewer_id: UUID):
    return (
        select(AccountBlock.blocked_id).where(AccountBlock.owner_id == viewer_id)
        .union_all(select(AccountBlock.owner_id).where(AccountBlock.blocked_id == viewer_id))
    )
