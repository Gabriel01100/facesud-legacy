from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AdminAssignment(Base):
    __tablename__ = "admin_assignments"
    __table_args__ = (
        CheckConstraint("scope = 'platform'", name="ck_admin_platform_scope"),
        CheckConstraint(
            "role IN ('administrator', 'moderator', 'support', 'verifier', 'editor', 'analyst')",
            name="ck_admin_assignment_role",
        ),
    )

    account_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(24))
    scope: Mapped[str] = mapped_column(String(24), default="platform")


class AdminAuditEvent(Base):
    __tablename__ = "admin_audit_events"
    __table_args__ = (
        Index("ix_admin_audit_resource", "resource", "resource_id", "created_at"),
        Index("ix_admin_audit_recent", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column()
    action: Mapped[str] = mapped_column(String(40))
    resource: Mapped[str] = mapped_column(String(24))
    resource_id: Mapped[UUID | None] = mapped_column()
    outcome: Mapped[str] = mapped_column(String(16), default="success")
    reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
