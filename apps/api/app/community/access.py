from sqlalchemy import and_, or_, select
from sqlalchemy.orm import aliased

from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus


def has_active_membership(account_id):
    return (
        select(UnitMembership.id)
        .join(OrganizationUnit, OrganizationUnit.id == UnitMembership.unit_id)
        .where(UnitMembership.account_id == account_id, UnitMembership.status == MembershipStatus.APPROVED,
               OrganizationUnit.status == UnitStatus.ACTIVE)
        .correlate_except(UnitMembership, OrganizationUnit)
        .exists()
    )


def has_unit_access(account_id, unit_id):
    """An approved local link grants access to its active hierarchy of units."""
    direct = aliased(OrganizationUnit)
    parent = aliased(OrganizationUnit)
    grandparent = aliased(OrganizationUnit)
    # Community permits up to branch → ward → stake.
    return (
        select(UnitMembership.id)
        .select_from(UnitMembership)
        .join(direct, and_(direct.id == UnitMembership.unit_id, direct.status == UnitStatus.ACTIVE))
        .outerjoin(parent, and_(parent.id == direct.parent_id, parent.status == UnitStatus.ACTIVE))
        .outerjoin(grandparent, and_(grandparent.id == parent.parent_id, grandparent.status == UnitStatus.ACTIVE))
        .where(
            UnitMembership.account_id == account_id,
            UnitMembership.status == MembershipStatus.APPROVED,
            or_(direct.id == unit_id, parent.id == unit_id, grandparent.id == unit_id),
        )
        .correlate_except(UnitMembership, direct, parent, grandparent)
        .exists()
    )


def share_community(account_id, other_id):
    return (
        select(OrganizationUnit.id)
        .where(has_unit_access(account_id, OrganizationUnit.id), has_unit_access(other_id, OrganizationUnit.id))
        .correlate_except(OrganizationUnit)
        .exists()
    )
