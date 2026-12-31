from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.identity.security import new_opaque_token, token_digest
from app.models.identity import RegistrationInvite

INVITATION_LIFETIME = timedelta(days=7)


def _available_at(now: datetime):
    return (
        RegistrationInvite.used_at.is_(None),
        RegistrationInvite.revoked_at.is_(None),
        RegistrationInvite.expires_at > now,
    )


def issue_invite(db: Session, issuer_id: UUID) -> tuple[RegistrationInvite, str]:
    now = datetime.now(UTC)
    token = new_opaque_token()
    invite = RegistrationInvite(
        issued_by=issuer_id, token_hash=token_digest(token), created_at=now, expires_at=now + INVITATION_LIFETIME,
    )
    db.add(invite)
    db.flush()
    return invite, token


def list_available_invites(db: Session) -> list[RegistrationInvite]:
    query = select(RegistrationInvite).where(*_available_at(datetime.now(UTC)))
    return list(db.scalars(query.order_by(RegistrationInvite.created_at.desc())))


def redeem_invite(db: Session, token: str) -> bool:
    now = datetime.now(UTC)
    return db.scalar(
        update(RegistrationInvite)
        .where(RegistrationInvite.token_hash == token_digest(token), *_available_at(now))
        .values(used_at=now)
        .returning(RegistrationInvite.id)
    ) is not None


def revoke_invite(db: Session, invite_id: UUID) -> bool:
    now = datetime.now(UTC)
    return db.scalar(
        update(RegistrationInvite)
        .where(RegistrationInvite.id == invite_id, *_available_at(now))
        .values(revoked_at=now)
        .returning(RegistrationInvite.id)
    ) is not None
