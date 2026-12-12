from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admin.audit import record_event
from app.identity.account_management import lock_account
from app.identity.security import DUMMY_PASSWORD_HASH, verify_password
from app.identity.sessions import normalize_email
from app.models.identity import Account, AccountStatus, PasswordCredential
from app.models.profile import UserProfile
from app.profiles.usernames import normalize_username


def resolve_login_email(db: Session, identifier: str) -> str:
    identifier = identifier.strip()
    if not identifier.startswith("@") and "@" in identifier:
        return identifier
    username = normalize_username(identifier)
    email = db.scalar(
        select(Account.email_normalized)
        .join(UserProfile, UserProfile.account_id == Account.id)
        .where(UserProfile.username == username)
    )
    # Unknown handles share a bucket across case variants and optional @.
    return email or f"@{username}"


def authenticate_local_account(db: Session, email: str, password: str) -> Account | None:
    try:
        normalized_email = normalize_email(email)
    except ValueError:
        normalized_email = ""

    account = (
        db.scalar(
            select(Account)
            .join(PasswordCredential)
            .where(Account.email_normalized == normalized_email)
        )
        if normalized_email
        else None
    )

    if account is None:
        verify_password(DUMMY_PASSWORD_HASH, password[:1024])
        return None

    credential = account.password_credential
    if credential is None or len(password) > 1024 or not verify_password(credential.password_hash, password):
        return None

    now = datetime.now(UTC)
    if account.status == AccountStatus.SUSPENDED and _suspension_elapsed(account, now):
        account = lock_account(db, account.id)
        if account is None:
            return None
        if account.status == AccountStatus.SUSPENDED and _suspension_elapsed(account, now):
            credential = account.password_credential
            if credential is None or not verify_password(credential.password_hash, password):
                return None
            account.status = AccountStatus.ACTIVE
            account.suspended_until = None
            record_event(db, account.id, "suspension_expired", "account", account.id)
            db.flush()
    if account.status != AccountStatus.ACTIVE:
        return None

    return account


def _suspension_elapsed(account: Account, now: datetime) -> bool:
    until = account.suspended_until
    return until is not None and (until if until.tzinfo else until.replace(tzinfo=UTC)) <= now
