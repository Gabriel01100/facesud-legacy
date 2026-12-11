from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.identity.security import verify_password
from app.models.account_management import AccountMediaDeletion
from app.models.identity import Account, AccountStatus, PasswordCredential, PasswordResetToken, UserSession
from app.models.media import MediaAsset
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
    db.add_all(AccountMediaDeletion(storage_key=key) for key in keys)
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
