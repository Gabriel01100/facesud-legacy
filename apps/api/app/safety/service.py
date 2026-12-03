from uuid import UUID

from sqlalchemy import and_, delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.account_block import AccountBlock
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import Account, AccountStatus
from app.models.profile import UserProfile
from app.social.content import TargetKind, visible_content_author


class BlockOwnAccount(Exception):
    pass


def block_from_content(db: Session, *, owner_id: UUID, kind: TargetKind, target_id: UUID) -> None:
    author_id, _ = visible_content_author(db, viewer_id=owner_id, kind=kind, target_id=target_id)
    if author_id == owner_id:
        raise BlockOwnAccount
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    db.execute(
        insert(AccountBlock)
        .values(owner_id=owner_id, blocked_id=author_id)
        .on_conflict_do_nothing(index_elements=["owner_id", "blocked_id"])
    )


def list_blocks(db: Session, *, owner_id: UUID, after: UUID | None, limit: int):
    own_unit = (
        select(UnitMembership.unit_id)
        .join(OrganizationUnit, OrganizationUnit.id == UnitMembership.unit_id)
        .where(
            UnitMembership.account_id == owner_id,
            UnitMembership.status == MembershipStatus.APPROVED,
            OrganizationUnit.status == UnitStatus.ACTIVE,
        )
        .correlate(None)
        .scalar_subquery()
    )
    query = (
        select(AccountBlock.id, UserProfile.display_name, UserProfile.username)
        .select_from(AccountBlock)
        .outerjoin(
            UnitMembership,
            and_(
                UnitMembership.account_id == AccountBlock.blocked_id,
                UnitMembership.status == MembershipStatus.APPROVED,
                UnitMembership.unit_id == own_unit,
            ),
        )
        .outerjoin(
            Account,
            and_(Account.id == UnitMembership.account_id, Account.status == AccountStatus.ACTIVE),
        )
        .outerjoin(UserProfile, UserProfile.account_id == Account.id)
        .where(AccountBlock.owner_id == owner_id)
        .order_by(AccountBlock.id)
    )
    if after is not None:
        query = query.where(AccountBlock.id > after)
    return list(db.execute(query.limit(limit)))


def remove_block(db: Session, *, owner_id: UUID, block_id: UUID) -> None:
    db.execute(delete(AccountBlock).where(AccountBlock.id == block_id, AccountBlock.owner_id == owner_id))
