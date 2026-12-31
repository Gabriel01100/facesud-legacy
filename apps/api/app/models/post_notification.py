from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PostNotification(Base):
    __tablename__ = "notifications_posts"
    __table_args__ = (Index("ix_post_notice_recipient_created", "recipient_id", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    recipient_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    post_id: Mapped[UUID] = mapped_column(ForeignKey("social_posts.id", ondelete="CASCADE"), index=True)
    reaction_id: Mapped[UUID | None] = mapped_column(ForeignKey("social_reactions.id", ondelete="CASCADE"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
