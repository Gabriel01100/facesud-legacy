from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RequestNoticeKind(StrEnum):
    COMMUNITY_REQUEST = "community_request"
    COMMUNITY_ACCEPTED = "community_accepted"
    COMMUNITY_REJECTED = "community_rejected"
    COMMUNITY_NEEDS_INFO = "community_needs_info"
    MESSAGE_REQUEST = "message_request"
    MESSAGE_ACCEPTED = "message_accepted"
    FRIEND_REQUEST = "friend_request"
    FRIEND_ACCEPTED = "friend_accepted"


class RequestNotification(Base):
    __tablename__ = "notifications_requests"
    __table_args__ = (Index("ix_request_notice_recipient_created", "recipient_id", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    recipient_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    kind: Mapped[RequestNoticeKind] = mapped_column(
        Enum(RequestNoticeKind, native_enum=False, length=24, values_callable=lambda kinds: [kind.value for kind in kinds])
    )
    membership_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("community_unit_memberships.id", ondelete="CASCADE"), index=True
    )
    message_request_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("messaging_requests.id", ondelete="CASCADE"), index=True
    )
    friendship_id: Mapped[UUID | None] = mapped_column(ForeignKey("friends_connections.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
