from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PrivateMessage(Base):
    __tablename__ = "messaging_messages"
    __table_args__ = (
        CheckConstraint(
            "(length(body) > 0 AND audio_key IS NULL AND audio_size IS NULL AND audio_duration_ms IS NULL)"
            " OR (body = '' AND audio_key IS NOT NULL AND audio_size IS NOT NULL AND audio_duration_ms IS NOT NULL"
            " AND audio_size > 0 AND audio_duration_ms BETWEEN 1 AND 120000)",
            name="ck_messaging_message_content",
        ),
        Index("ix_message_request_created", "request_id", "created_at", "id"),
        Index("ix_message_unread_by_request", "request_id", "sender_id",
              postgresql_where=text("read_at IS NULL"), sqlite_where=text("read_at IS NULL")),
        Index("ix_message_read_by_sender", "request_id", "sender_id", "created_at", "id",
              postgresql_where=text("read_at IS NOT NULL"), sqlite_where=text("read_at IS NOT NULL")),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(ForeignKey("messaging_requests.id", ondelete="CASCADE"))
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(Text)
    audio_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    audio_size: Mapped[int | None]
    audio_duration_ms: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notice_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
