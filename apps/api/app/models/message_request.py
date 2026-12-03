from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class MessageRequest(Base):
    __tablename__ = "messaging_requests"
    __table_args__ = (
        UniqueConstraint("account_low", "account_high", name="uq_message_request_pair"),
        CheckConstraint("account_low < account_high", name="ck_message_request_order"),
        CheckConstraint("sender_id IN (account_low, account_high)", name="ck_message_request_sender"),
        Index("ix_message_request_account_high", "account_high"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    account_low: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    account_high: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("identity_accounts.id", ondelete="CASCADE"))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
