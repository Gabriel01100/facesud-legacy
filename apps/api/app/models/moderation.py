import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ContentReport(Base):
    __tablename__ = "moderation_content_reports"
    __table_args__ = (
        Index("ix_moderation_reporter_target", "reporter_id", "target_kind", "target_id"),
        Index(
            "uq_moderation_open_reporter_target", "reporter_id", "target_kind", "target_id", unique=True,
            sqlite_where=text("resolved_at IS NULL"), postgresql_where=text("resolved_at IS NULL"),
        ),
        CheckConstraint("target_kind IN ('post', 'comment', 'account', 'image', 'sector')", name="ck_moderation_target_kind"),
        CheckConstraint(
            "(decision IS NULL AND resolved_at IS NULL AND resolution_note IS NULL AND resolver_id IS NULL)"
            " OR (decision IN ('dismiss', 'hide') AND decision IS NOT NULL"
            " AND resolved_at IS NOT NULL AND resolution_note IS NOT NULL)",
            name="ck_moderation_resolution",
        ),
        Index("ix_moderation_unit_queue", "unit_id", "resolved_at", "created_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("community_organization_units.id", ondelete="RESTRICT"))
    reporter_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("identity_accounts.id", ondelete="SET NULL"))
    target_kind: Mapped[str] = mapped_column(String(8))
    # Keep the report and its resolution if the author later deletes the target.
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    reason: Mapped[str] = mapped_column(String(24))
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    review_stage: Mapped[str | None] = mapped_column(String(16))
    priority: Mapped[str | None] = mapped_column(String(12))
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("identity_accounts.id", ondelete="SET NULL"))
    decision: Mapped[str | None] = mapped_column(String(8))
    resolution_note: Mapped[str | None] = mapped_column(String(500))
    resolver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("identity_accounts.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
