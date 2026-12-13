import uuid
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.community import require_reviewer
from app.api.dependencies.identity import get_current_session, get_passive_session, require_csrf
from app.community.access import has_unit_access
from app.community.sectors import sector_in_unit
from app.core.database import get_db
from app.events.service import due_reminders, save_response, shared_attendees, unit_calendar, visible_events
from app.models.community import OrganizationUnit
from app.models.community_event import CommunityEvent, EventResponse
from app.models.identity import UserSession

router = APIRouter(prefix="/api/v1/community", tags=["community events"])


class EventCreate(BaseModel):
    sector_id: uuid.UUID | None = None
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    event_type: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    starts_at: AwareDatetime
    presiding_authority: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class EventPreference(BaseModel):
    attendance: Literal["accepted", "declined"] | None
    reminder_enabled: bool
    share_attendance: bool = False


class EventResponseItem(EventPreference):
    accepted_names: list[str] = Field(default_factory=list)


class EventItem(EventCreate, EventResponseItem):
    id: uuid.UUID
    unit_id: uuid.UUID
    unit_name: str


def _item(event: CommunityEvent, unit_name: str, preference: EventResponse | None = None,
          accepted_names: list[str] | None = None) -> EventItem:
    return EventItem(
        id=event.id, unit_id=event.unit_id, unit_name=unit_name, title=event.title, sector_id=event.sector_id,
        event_type=event.event_type, presiding_authority=event.presiding_authority,
        starts_at=event.starts_at.replace(tzinfo=timezone.utc) if event.starts_at.tzinfo is None else event.starts_at,
        attendance=preference.attendance if preference else None,
        reminder_enabled=preference.reminder_enabled if preference else False,
        share_attendance=preference.share_attendance if preference else False,
        accepted_names=accepted_names or [],
    )


def _accessible_unit(db: Session, account_id: uuid.UUID, unit_id: uuid.UUID) -> OrganizationUnit:
    unit = db.scalar(select(OrganizationUnit).where(
        OrganizationUnit.id == unit_id, has_unit_access(account_id, OrganizationUnit.id),
    ))
    if unit is None:
        raise HTTPException(404, "Comunidad no disponible.")
    return unit


@router.get("/units/{unit_id}/events", response_model=list[EventItem])
def list_events(
    unit_id: uuid.UUID, sector_id: uuid.UUID | None = None, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db),
):
    _accessible_unit(db, session.account_id, unit_id)
    if sector_id is not None and db.scalar(sector_in_unit(sector_id, unit_id)) is None:
        raise HTTPException(404, "Sector no disponible.")
    query = unit_calendar(session.account_id, unit_id, datetime.now(timezone.utc), sector_id)
    rows = db.execute(query).all()
    attendees = shared_attendees(db, session.account_id, [event.id for event, _, _ in rows])
    return [_item(event, name, response, attendees.get(event.id)) for event, name, response in rows]


@router.post("/units/{unit_id}/events", response_model=EventItem, status_code=201)
def create_event(
    unit_id: uuid.UUID, data: EventCreate,
    session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
):
    if data.sector_id is None:
        require_reviewer(session, db)
    unit = _accessible_unit(db, session.account_id, unit_id)
    if data.sector_id is not None and db.scalar(sector_in_unit(data.sector_id, unit_id)) is None:
        raise HTTPException(404, "Sector no disponible.")
    if data.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(422, "Elegí una fecha de inicio futura.")
    event = CommunityEvent(unit_id=unit.id, **data.model_dump(exclude={"starts_at"}),
                           starts_at=data.starts_at.astimezone(timezone.utc))
    db.add(event)
    db.flush()
    return _item(event, unit.name)


@router.get("/events/upcoming", response_model=list[EventItem])
def get_upcoming(
    limit: int = Query(default=5, ge=1, le=20), session: UserSession = Depends(get_passive_session),
    db: Session = Depends(get_db),
):
    query = visible_events(session.account_id).where(CommunityEvent.starts_at > datetime.now(timezone.utc))
    return [_item(*row) for row in db.execute(query.limit(limit))]


@router.get("/events/reminders", response_model=list[EventItem])
def get_reminders(session: UserSession = Depends(get_passive_session), db: Session = Depends(get_db)):
    return [_item(*row) for row in db.execute(due_reminders(session.account_id, datetime.now(timezone.utc)))]


@router.put("/events/{event_id}/response", response_model=EventResponseItem)
def respond(
    event_id: uuid.UUID, data: EventPreference,
    session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
):
    exists = db.execute(visible_events(session.account_id).where(
        CommunityEvent.id == event_id, CommunityEvent.starts_at > datetime.now(timezone.utc),
    )).first()
    if exists is None:
        raise HTTPException(404, "Actividad no disponible.")
    shared = data.attendance == "accepted" and data.share_attendance
    save_response(db, event_id, session.account_id, data.attendance, data.reminder_enabled, shared)
    return EventResponseItem(
        attendance=data.attendance, reminder_enabled=data.reminder_enabled, share_attendance=shared,
        accepted_names=shared_attendees(db, session.account_id, [event_id]).get(event_id, []),
    )
