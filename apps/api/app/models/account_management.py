from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AccountAdministrationAction(Base):
    __tablename__ = "identity_administration_actions"
    __table_args__ = (
        CheckConstraint("action IN ('suspend', 'reactivate', 'delete')", name="ck_identity_admin_action"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    # Preserve the audit trail even after either account is erased.
    actor_id: Mapped[UUID] = mapped_column(index=True)
    target_id: Mapped[UUID] = mapped_column(index=True)
    action: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AccountMediaDeletion(Base):
    __tablename__ = "media_account_deletions"

    storage_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
