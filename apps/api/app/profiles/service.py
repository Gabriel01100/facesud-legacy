from datetime import date
from unicodedata import normalize
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.community.access import share_community
from app.friends.policy import are_friends
from app.friends.suggestions import existing_connection, suggestion_signals
from app.models.comment import Comment
from app.models.identity import Account, AccountStatus
from app.models.post import Post
from app.models.profile import PeopleSearchHistory, UserProfile
from app.safety.policy import accounts_can_interact
from app.social.content import TargetKind, visible_content_author
from app.social.visibility import original_personal_audience


def get_profile_for_owner(db: Session, account_id: UUID) -> tuple[UserProfile | None, Account]:
    account = db.scalar(select(Account).where(Account.id == account_id))
    if account is None:
        raise LookupError("Account not found")
    profile = db.scalar(select(UserProfile).where(UserProfile.account_id == account_id))
    return profile, account


def get_username(db: Session, account_id: UUID) -> str | None:
    return db.scalar(select(UserProfile.username).where(UserProfile.account_id == account_id))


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
                "marital_status": None,
            }
            for key, item in presentation.items():
                setattr(profile, key, item)
        else:
            setattr(profile, field, value)

    db.flush()
    return profile, account


def get_community_profile(
    db: Session, *, viewer_id: UUID, kind: TargetKind, content_id: UUID,
) -> tuple[UUID, UserProfile | None, bool]:
    account_id, unit_id = visible_content_author(
        db, kind=kind, target_id=content_id, viewer_id=viewer_id, lock=False
    )
    profile = db.scalar(select(UserProfile).where(UserProfile.account_id == account_id))
    if unit_id is not None or account_id == viewer_id:
        return account_id, profile, True
    # A new feed entry reveals the author's visible identity, while detailed
    # profile fields still follow friendship or a shared community.
    profile_access = select(or_(
        Post.members_since.is_(None),
        and_(Post.created_at < Post.members_since, original_personal_audience(viewer_id)),
        are_friends(viewer_id, account_id),
        share_community(viewer_id, account_id),
    )).select_from(Post)
    if kind == "post":
        profile_access = profile_access.where(Post.id == content_id)
    else:
        profile_access = profile_access.join(Comment, Comment.post_id == Post.id).where(Comment.id == content_id)
    return account_id, profile, bool(db.scalar(profile_access))

def directory_profiles(viewer_id: UUID):
    return select(UserProfile).join(Account, Account.id == UserProfile.account_id).where(
        UserProfile.username.is_not(None),
        Account.status == AccountStatus.ACTIVE,
        Account.id != viewer_id,
        accounts_can_interact(viewer_id, Account.id),
    )


def suggested_people(db: Session, viewer_id: UUID, limit: int):
    signals = suggestion_signals(viewer_id)
    query = (
        directory_profiles(viewer_id)
        .join(signals, signals.c.account_id == UserProfile.account_id)
        .where(~existing_connection(viewer_id, UserProfile.account_id))
        .add_columns(signals.c.mutual_friends, signals.c.related_community)
        .order_by(signals.c.mutual_friends.desc(), signals.c.related_community.desc(),
                  UserProfile.username, UserProfile.id)
        .limit(limit)
    )
    return list(db.execute(query))


_NAME_DIACRITICS = "ÁÉÍÓÚÜÑáéíóúüñ"
_NAME_PLAIN = "AEIOUUNaeiouun"
_NAME_TRANSLATION = str.maketrans(_NAME_DIACRITICS, _NAME_PLAIN)


def search_people(db: Session, viewer_id: UUID, term: str, offset: int, limit: int) -> list[UserProfile]:
    name = UserProfile.display_name
    if db.get_bind().dialect.name == "sqlite":
        for accented, plain in zip(_NAME_DIACRITICS, _NAME_PLAIN, strict=True):
            name = func.replace(name, accented, plain)
    else:
        name = func.translate(name, _NAME_DIACRITICS, _NAME_PLAIN)
    name = func.lower(name)
    name_term = normalize("NFC", term).translate(_NAME_TRANSLATION).lower()
    priority = case(
        (func.lower(UserProfile.username) == term.lower(), 0),
        (UserProfile.username.istartswith(term, autoescape=True), 1),
        (name.startswith(name_term, autoescape=True), 2),
        else_=3,
    )
    return list(db.scalars(directory_profiles(viewer_id)
        .where(or_(name.contains(name_term, autoescape=True),
                   UserProfile.username.icontains(term, autoescape=True)))
        .order_by(priority, name, UserProfile.username, UserProfile.id)
        .offset(offset).limit(limit)))


def people_search_history(db: Session, account_id: UUID) -> list[str]:
    return db.scalar(select(PeopleSearchHistory.terms).where(PeopleSearchHistory.account_id == account_id)) or []


def update_people_search_history(db: Session, account_id: UUID, term: str | None) -> None:
    # Serialize both first-time creation and clearing against searches by the same account.
    db.scalar(select(Account.id).where(Account.id == account_id).with_for_update())
    history = db.get(PeopleSearchHistory, account_id)
    if term is None:
        if history is not None:
            db.delete(history)
        return
    if history is None:
        db.add(PeopleSearchHistory(account_id=account_id, terms=[term]))
        return
    key = term.removeprefix("@").strip().casefold()
    history.terms = [term, *(old for old in history.terms if old.removeprefix("@").strip().casefold() != key)][:5]
