import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, Index, Text, Uuid, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Post(Base):
    __tablename__ = "social_posts"
    __table_args__ = (
        ForeignKeyConstraint(["sector_id", "unit_id"], ["community_sectors.id", "community_sectors.unit_id"],
                             name="fk_social_posts_sector", ondelete="RESTRICT"),
        CheckConstraint("members_since IS NULL OR unit_id IS NULL", name="ck_post_members_scope"),
        CheckConstraint("sector_id IS NULL OR unit_id IS NOT NULL", name="ck_social_posts_sector_unit"),
        Index("ix_social_posts_sector_created", "sector_id", "created_at", "id"),
        Index("ix_social_posts_unit_created", "unit_id", "created_at", "id"),
        Index("ix_social_posts_author_created", "author_account_id", "created_at"),
        CheckConstraint("scripture_id IS NULL OR unit_id IS NULL", name="ck_post_scripture_personal"),
        CheckConstraint("scripture_id IS NOT NULL OR length(body) > 0 OR image_only", name="ck_post_has_content"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    author_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("identity_accounts.id", ondelete="CASCADE"), nullable=False
    )
    unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("community_organization_units.id", ondelete="RESTRICT")
    )
    sector_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    scripture_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("spiritual_references.id", name="fk_post_scripture", ondelete="RESTRICT"),
    )
    members_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    image_only: Mapped[bool] = mapped_column(default=False, server_default=false())
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
