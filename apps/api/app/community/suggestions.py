from uuid import UUID

from sqlalchemy import func, select, union
from sqlalchemy.orm import Session

from app.community.access import approved_unit_paths, has_unit_access
from app.friends.policy import accepted_friend_ids
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus
from app.models.identity import Account, AccountStatus
from app.safety.policy import blocked_account_ids


def suggested_units(db: Session, account_id: UUID) -> list[OrganizationUnit]:
    friends = select(Account.id).where(
        Account.id.in_(accepted_friend_ids(account_id)),
        Account.id.not_in(blocked_account_ids(account_id)),
        Account.status == AccountStatus.ACTIVE,
    )
    paths = approved_unit_paths(friends).cte()
    # A friend's direct and inherited links can point to the same unit.
    affiliations = union(
        select(paths.c.account_id, paths.c.unit_id),
        select(paths.c.account_id, paths.c.parent_id).where(paths.c.parent_id.is_not(None)),
        select(paths.c.account_id, paths.c.grandparent_id).where(paths.c.grandparent_id.is_not(None)),
    ).subquery()
    ranking = select(
        affiliations.c.unit_id, func.count().label("friends"),
    ).group_by(affiliations.c.unit_id).subquery()
    pending = select(UnitMembership.id).where(
        UnitMembership.account_id == account_id,
        UnitMembership.unit_id == OrganizationUnit.id,
        UnitMembership.status == MembershipStatus.PENDING,
    ).exists()
    return list(db.scalars(
        select(OrganizationUnit)
        .outerjoin(ranking, ranking.c.unit_id == OrganizationUnit.id)
        .where(OrganizationUnit.status == UnitStatus.ACTIVE, ~has_unit_access(account_id, OrganizationUnit.id), ~pending)
        .order_by(func.coalesce(ranking.c.friends, 0).desc(), OrganizationUnit.name, OrganizationUnit.id)
        .limit(5)
    ))
