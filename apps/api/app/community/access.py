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


def _approved_paths():
    direct = aliased(OrganizationUnit)
    parent = aliased(OrganizationUnit)
    grandparent = aliased(OrganizationUnit)
    # Community permits up to branch → ward → stake.
    query = (
        select(UnitMembership.id)
        .select_from(UnitMembership)
        .join(direct, and_(direct.id == UnitMembership.unit_id, direct.status == UnitStatus.ACTIVE))
        .outerjoin(parent, and_(parent.id == direct.parent_id, parent.status == UnitStatus.ACTIVE))
        .outerjoin(grandparent, and_(grandparent.id == parent.parent_id, grandparent.status == UnitStatus.ACTIVE))
        .where(UnitMembership.status == MembershipStatus.APPROVED)
    )
    return query, direct, parent, grandparent


def has_unit_access(account_id, unit_id):
    """An approved local link grants access to its active hierarchy of units."""
    query, direct, parent, grandparent = _approved_paths()
    return query.where(
        UnitMembership.account_id == account_id,
        or_(direct.id == unit_id, parent.id == unit_id, grandparent.id == unit_id),
    ).correlate_except(UnitMembership, direct, parent, grandparent).exists()


def approved_unit_paths(account_ids):
    query, direct, parent, grandparent = _approved_paths()
    return query.where(UnitMembership.account_id.in_(account_ids)).with_only_columns(
        UnitMembership.account_id, direct.id.label("unit_id"),
        parent.id.label("parent_id"), grandparent.id.label("grandparent_id"),
    )


def share_community(account_id, other_id):
    return (
        select(OrganizationUnit.id)
        .where(has_unit_access(account_id, OrganizationUnit.id), has_unit_access(other_id, OrganizationUnit.id))
        .correlate_except(OrganizationUnit)
        .exists()
    )
