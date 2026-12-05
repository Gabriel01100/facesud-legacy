from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import Account
from app.models.profile import UserProfile
from app.social.content import TargetKind, visible_content_author


def get_profile_for_owner(db: Session, account_id: UUID) -> tuple[UserProfile | None, Account]:
    account = db.scalar(select(Account).where(Account.id == account_id))
    if account is None:
        raise LookupError("Account not found")
    profile = db.scalar(select(UserProfile).where(UserProfile.account_id == account_id))
    return profile, account


def update_profile_for_owner(
    db: Session,
    account_id: UUID,
    *,
    changes: dict[str, str | dict[str, str | date | int | bool | None] | None],
) -> tuple[UserProfile, Account]:
    # Serialize first-time profile creation and username changes for this account.
    account = db.scalar(select(Account).where(Account.id == account_id).with_for_update())
    if account is None:
        raise LookupError("Account not found")

    profile = db.scalar(select(UserProfile).where(UserProfile.account_id == account_id).with_for_update())
    if profile is None:
        profile = UserProfile(account_id=account_id)
        db.add(profile)

    for field, value in changes.items():
        if field == "mission":
            mission = value if isinstance(value, dict) else {}
            profile.mission_place = mission.get("place")
            profile.mission_start = mission.get("start")
            profile.mission_end = mission.get("end")
        elif field == "presentation":
            presentation = value if isinstance(value, dict) else {
                "member_activity": None, "presentation_age": None, "temple_recommend": None,
                "marital_status": None, "presentation_visibility": "private",
            }
            for key, item in presentation.items():
                setattr(profile, key, item)
        else:
            setattr(profile, field, value)

    db.flush()
    return profile, account


def get_community_profile(
    db: Session, *, viewer_id: UUID, kind: TargetKind, content_id: UUID,
) -> tuple[UUID, UserProfile | None]:
    account_id, _ = visible_content_author(
        db, kind=kind, target_id=content_id, viewer_id=viewer_id, lock=False
    )
    return account_id, db.scalar(select(UserProfile).where(UserProfile.account_id == account_id))
