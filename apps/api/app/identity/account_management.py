from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.identity.security import verify_password
from app.media.account_cleanup import queue_media_deletions
from app.models.identity import Account, AccountStatus, PasswordCredential, PasswordResetToken, UserSession
from app.models.media import MediaAsset
from app.models.message_request import MessageRequest
from app.models.private_message import PrivateMessage
from app.models.profile_avatar import ProfileAvatar


def lock_account(db: Session, account_id: UUID):
    return db.scalar(select(Account).where(Account.id == account_id).with_for_update().execution_options(
        populate_existing=True,
    ))


def validate_current_password(db: Session, account_id: UUID, password: str) -> bool:
    credential = db.get(PasswordCredential, account_id)
    return credential is not None and verify_password(credential.password_hash, password)


def erase_account(db: Session, account: Account) -> list[str]:
    keys = list(db.scalars(select(MediaAsset.storage_key).where(MediaAsset.owner_account_id == account.id)))
    avatar = db.scalar(select(ProfileAvatar.storage_key).where(ProfileAvatar.account_id == account.id))
    if avatar is not None:
        keys.append(avatar)
    conversations = select(MessageRequest.id).where(or_(
        MessageRequest.account_low == account.id, MessageRequest.account_high == account.id,
    ))
    # Wait for in-flight sends and collect audio from both sides before cascading.
    db.scalars(conversations.order_by(MessageRequest.id).with_for_update()).all()
    keys.extend(db.scalars(select(PrivateMessage.audio_key).where(
        PrivateMessage.request_id.in_(conversations), PrivateMessage.audio_key.is_not(None),
    )))
    queue_media_deletions(db, keys)
    db.execute(delete(Account).where(Account.id == account.id))
    db.flush()
    return keys


def suspend_account(db: Session, account: Account, *, until: datetime | None = None, disable: bool = False):
    account.status = AccountStatus.DISABLED if disable else AccountStatus.SUSPENDED
    account.suspended_until = until
    db.execute(update(UserSession).where(
        UserSession.account_id == account.id, UserSession.revoked_at.is_(None),
    ).values(revoked_at=datetime.now(UTC)))
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.account_id == account.id))
