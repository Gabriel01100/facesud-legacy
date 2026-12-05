import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.community.access import has_unit_access
from app.models.community import OrganizationUnit, UnitStatus
from app.models.community_event import CommunityEvent, EventResponse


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
    attendance: str | None, reminder_enabled: bool,
) -> None:
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    response = {"attendance": attendance, "reminder_enabled": reminder_enabled}
    db.execute(insert(EventResponse).values(
        event_id=event_id, account_id=account_id, **response,
    ).on_conflict_do_update(index_elements=["event_id", "account_id"], set_=response))
