from __future__ import annotations

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Index, String, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UnitType(str, enum.Enum):
    BRANCH = "branch"
    WARD = "ward"
    STAKE = "stake"


class UnitStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class MembershipStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVOKED = "revoked"


class OrganizationUnit(Base):
    __tablename__ = "community_organization_units"
    __table_args__ = (Index("uq_community_unit_name", "unit_type", "name_key", unique=True),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("community_organization_units.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    unit_type: Mapped[UnitType] = mapped_column(Enum(UnitType, native_enum=False, length=16, values_callable=lambda members: [item.value for item in members]), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    name_key: Mapped[str | None] = mapped_column(Text)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    administrative_area: Mapped[str | None] = mapped_column(String(120), nullable=True)
    locality: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[UnitStatus] = mapped_column(
        Enum(UnitStatus, native_enum=False, length=16, values_callable=lambda members: [item.value for item in members]), nullable=False, default=UnitStatus.ACTIVE
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class UnitMembership(Base):
    __tablename__ = "community_unit_memberships"
    __table_args__ = (
        Index(
            "uq_community_pending_account_unit", "account_id", "unit_id", unique=True,
            sqlite_where=text("status = 'pending'"), postgresql_where=text("status = 'pending'"),
        ),
        Index(
            "uq_community_approved_account_unit", "account_id", "unit_id", unique=True,
            sqlite_where=text("status = 'approved'"), postgresql_where=text("status = 'approved'"),
        ),
        Index("ix_community_membership_account_status", "account_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("community_organization_units.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[MembershipStatus] = mapped_column(
        Enum(MembershipStatus, native_enum=False, length=16, values_callable=lambda members: [item.value for item in members]), nullable=False, default=MembershipStatus.PENDING
    )
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    review_stage: Mapped[str | None] = mapped_column(String(16))
    follow_up: Mapped[str | None] = mapped_column(String(500))
    follow_up_reply: Mapped[str | None] = mapped_column(String(500))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewer_account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_accounts.id", ondelete="SET NULL"), nullable=True
    )
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class CommunityPostPreference(Base):
    __tablename__ = "community_post_preferences"

    unit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("community_organization_units.id", ondelete="CASCADE"), primary_key=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True, index=True,
    )
    enabled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CommunitySector(Base):
    __tablename__ = "community_sectors"
    __table_args__ = (
        UniqueConstraint("unit_id", "name_key", name="uq_community_sector_name"),
        UniqueConstraint("id", "unit_id", name="uq_community_sector_scope"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("community_organization_units.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(80))
    name_key: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(String(300))


class SectorClassMember(Base):
    __tablename__ = "community_sector_class_members"

    sector_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("community_sectors.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True, index=True)


class SectorClassTopic(Base):
    __tablename__ = "community_sector_class_topics"
    __table_args__ = (Index("ix_sector_class_topics_date", "sector_id", "class_date", "id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    sector_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("community_sectors.id", ondelete="CASCADE"))
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    class_date: Mapped[date] = mapped_column(Date)
    body: Mapped[str] = mapped_column(Text)
