import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Uuid, false
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CommunityEvent(Base):
    __tablename__ = "community_events"
    __table_args__ = (
        ForeignKeyConstraint(["sector_id", "unit_id"], ["community_sectors.id", "community_sectors.unit_id"],
                             name="fk_community_events_sector", ondelete="RESTRICT"),
        Index("ix_community_events_unit_start", "unit_id", "starts_at"),
        Index("ix_community_events_sector_start", "sector_id", "starts_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("community_organization_units.id", ondelete="RESTRICT"))
    sector_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    title: Mapped[str] = mapped_column(String(120))
    event_type: Mapped[str] = mapped_column(String(60))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    presiding_authority: Mapped[str] = mapped_column(String(120))


class EventResponse(Base):
    __tablename__ = "community_event_responses"
    __table_args__ = (
        CheckConstraint("attendance IN ('accepted', 'declined')", name="ck_event_response_attendance"),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("community_events.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True, index=True)
    attendance: Mapped[str | None] = mapped_column(String(8))
    reminder_enabled: Mapped[bool] = mapped_column(Boolean)
    share_attendance: Mapped[bool] = mapped_column(Boolean, server_default=false())
