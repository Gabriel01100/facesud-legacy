import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.community.access import has_unit_access
from app.models.community import OrganizationUnit, UnitStatus
from app.models.community_event import CommunityEvent, EventResponse
from app.models.identity import Account, AccountStatus
from app.models.profile import UserProfile
from app.safety.policy import accounts_can_interact
from app.profiles.presentation import identity_label


def visible_events(account_id: uuid.UUID):
    return (
        select(CommunityEvent, OrganizationUnit.name, EventResponse)
        .join(OrganizationUnit, OrganizationUnit.id == CommunityEvent.unit_id)
        .outerjoin(EventResponse, and_(
            EventResponse.event_id == CommunityEvent.id,
            EventResponse.account_id == account_id,
        ))
        .where(has_unit_access(account_id, CommunityEvent.unit_id))
        .order_by(CommunityEvent.starts_at, CommunityEvent.id)
    )


def unit_calendar(account_id: uuid.UUID, unit_id: uuid.UUID, now: datetime, sector_id: uuid.UUID | None = None):
    if sector_id is not None:
        return visible_events(account_id).where(
            CommunityEvent.unit_id == unit_id, CommunityEvent.sector_id == sector_id, CommunityEvent.starts_at > now,
        )
    # The same event is listed in each active descendant's calendar.
    units = OrganizationUnit.__table__
    ancestors = select(units.c.id, units.c.parent_id).where(
        units.c.id == unit_id, units.c.status == UnitStatus.ACTIVE,
    ).cte(recursive=True)
    ancestors = ancestors.union(
        select(units.c.id, units.c.parent_id)
        .join(ancestors, ancestors.c.parent_id == units.c.id)
        .where(units.c.status == UnitStatus.ACTIVE)
    )
    return visible_events(account_id).where(
        CommunityEvent.unit_id.in_(select(ancestors.c.id)), CommunityEvent.starts_at > now, CommunityEvent.sector_id.is_(None),
    )


def due_reminders(account_id: uuid.UUID, now: datetime):
    return visible_events(account_id).where(
        EventResponse.reminder_enabled.is_(True),
        CommunityEvent.starts_at > now,
        CommunityEvent.starts_at <= now + timedelta(hours=24),
    )


def save_response(
    db: Session, event_id: uuid.UUID, account_id: uuid.UUID,
    attendance: str | None, reminder_enabled: bool, share_attendance: bool,
) -> None:
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    response = {"attendance": attendance, "reminder_enabled": reminder_enabled, "share_attendance": share_attendance}
    db.execute(insert(EventResponse).values(
        event_id=event_id, account_id=account_id, **response,
    ).on_conflict_do_update(index_elements=["event_id", "account_id"], set_=response))



def shared_attendees(db: Session, viewer_id: uuid.UUID, event_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    if not event_ids:
        return {}
    rows = db.execute(
        select(EventResponse.event_id, UserProfile.visible_name, UserProfile.visible_username)
        .join(CommunityEvent, CommunityEvent.id == EventResponse.event_id)
        .join(Account, Account.id == EventResponse.account_id)
        .join(UserProfile, UserProfile.account_id == Account.id)
        .where(EventResponse.event_id.in_(event_ids), EventResponse.attendance == "accepted",
               EventResponse.share_attendance.is_(True), Account.status == AccountStatus.ACTIVE,
               has_unit_access(Account.id, CommunityEvent.unit_id), accounts_can_interact(viewer_id, Account.id))
        .order_by(UserProfile.visible_name, UserProfile.visible_username, Account.id)
    )
    names: dict[uuid.UUID, list[str]] = {}
    for event_id, display_name, username in rows:
        if display_name or username:
            names.setdefault(event_id, []).append(identity_label(display_name, username))
    return names
