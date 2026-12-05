from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.identity import Account, UserSession


def can_review(session: UserSession, db: Session) -> bool:
    account = db.get(Account, session.account_id)
    return account is not None and account.email_normalized in settings.community_reviewers


def require_reviewer(session: UserSession, db: Session) -> None:
    if not can_review(session, db):
        raise HTTPException(status_code=403, detail="Community reviewer permission required.")
