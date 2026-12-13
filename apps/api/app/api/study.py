from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, get_passive_session, require_csrf
from app.core.database import get_db
from app.models.identity import UserSession
from app.models.scripture import ScriptureCollection, ScriptureReference
from app.models.study import StudyActivity, StudyEntry, StudyGoal, StudyReminder, StudyTalk
from app.reading.service import goal_run_links, managing_run_id, reminders_for_due_reading
from app.spiritual.catalog import local_day
from app.study.activity import activity_for, record_activity, remove_activity
from app.study.schemas import (
    ActivityItem, ActivityKind, EntryDraft, EntryItem, EntrySearch, GoalAction, GoalDraft, GoalItem,
    ReminderDraft, ReminderItem, Summary, TalkDraft, TalkItem, TalkScripture, TalkSummary, Visit,
)
from app.study.service import (
    InvalidStudyReference, StudyConflict, StudyNotFound, apply_goal_action, entries_for, goals_for, owned_record,
    reminder_due, reminders_for, save_entry, search_entries, serialize_entries, update_goal,
)


class StudyRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def private_handler(request: Request):
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, "Revisá los datos ingresados.") from None
            except StudyNotFound:
                raise HTTPException(404, "Este registro no está disponible.") from None
            except InvalidStudyReference:
                raise HTTPException(422, "Una escritura seleccionada no está disponible.") from None
            except StudyConflict as error:
                raise HTTPException(409, str(error)) from None

        return private_handler


router = APIRouter(prefix="/api/v1/spiritual/study", tags=["personal study"], route_class=StudyRoute)


@router.get("/summary", response_model=Summary)
def summary(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    account_id = session.account_id
    records = {}
    for kind in ("journal", "note", "question"):
        query = entries_for(account_id, kind)
        if kind == "question":
            query = query.where(StudyEntry.question_status == "pending")
        records[kind] = serialize_entries(db, list(db.scalars(query.order_by(
            StudyEntry.created_at.desc(), StudyEntry.id.desc(),
        ).limit(3))))
    return Summary(
        journal=records["journal"], notes=records["note"], questions=records["question"],
        goals=list(db.scalars(goals_for(account_id).where(StudyGoal.status == "active").limit(3))),
        activity=list(db.scalars(activity_for(account_id).limit(5))),
    )


@router.post("/entries/search", response_model=list[EntryItem])
def search(criteria: EntrySearch, limit: int = Query(25, ge=1, le=50),
           session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    return serialize_entries(db, search_entries(db, session.account_id, criteria, limit))


@router.post("/entries", response_model=EntryItem, status_code=201)
def create_entry(data: EntryDraft, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    return serialize_entries(db, [save_entry(db, session.account_id, data)])[0]


@router.get("/entries/{entry_id}", response_model=EntryItem)
def read_entry(entry_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    return serialize_entries(db, [owned_record(db, StudyEntry, session.account_id, entry_id)])[0]


@router.put("/entries/{entry_id}", response_model=EntryItem)
def edit_entry(entry_id: UUID, data: EntryDraft, session: UserSession = Depends(require_csrf),
               db: Session = Depends(get_db)):
    entry = owned_record(db, StudyEntry, session.account_id, entry_id, lock=True)
    return serialize_entries(db, [save_entry(db, session.account_id, data, entry)])[0]


@router.delete("/entries/{entry_id}", status_code=204)
def delete_entry(entry_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    entry = owned_record(db, StudyEntry, session.account_id, entry_id, lock=True)
    remove_activity(db, session.account_id, entry.id, f"{entry.kind}_created")
    db.delete(entry)


@router.post("/visits", status_code=204)
def visit(data: Visit, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    if data.kind == "scripture":
        if db.get(ScriptureReference, data.reference_id) is None:
            raise StudyNotFound
        record_activity(db, session.account_id, "scripture_opened", data.reference_id)
    else:
        collection = owned_record(db, ScriptureCollection, session.account_id, data.collection_id, lock=True)
        record_activity(db, session.account_id, "collection_opened", collection.id)


@router.get("/history", response_model=list[ActivityItem])
def history(kind: ActivityKind | None = None, start: date | None = None, end: date | None = None,
            offset: int = Query(0, ge=0, le=2_147_483_500), limit: int = Query(25, ge=1, le=50),
            session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    if start and end and start > end:
        raise HTTPException(422, "El rango de fechas no es válido.")
    query = activity_for(session.account_id)
    if start:
        query = query.where(StudyActivity.day >= start)
    if end:
        query = query.where(StudyActivity.day <= end)
    if kind:
        query = query.where(StudyActivity.kind == kind)
    return list(db.scalars(query.limit(limit).offset(offset)))


@router.get("/goals", response_model=list[GoalItem])
def list_goals(offset: int = Query(0, ge=0, le=2_147_483_500), limit: int = Query(25, ge=1, le=50),
               session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    goals = list(db.scalars(goals_for(session.account_id).limit(limit).offset(offset)))
    runs = goal_run_links(db, session.account_id, [goal.id for goal in goals])
    return [GoalItem.model_validate(goal).model_copy(update={"reading_run_id": runs.get(goal.id)}) for goal in goals]


@router.get("/goals/{goal_id}", response_model=GoalItem)
def read_goal(goal_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    goal = owned_record(db, StudyGoal, session.account_id, goal_id)
    return GoalItem.model_validate(goal).model_copy(update={"reading_run_id": managing_run_id(db, session.account_id, goal.id)})


@router.post("/goals", response_model=GoalItem, status_code=201)
def create_goal(data: GoalDraft, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    goal = StudyGoal(account_id=session.account_id, status="active", progress=0,
                     created_at=datetime.now(UTC), **data.model_dump())
    db.add(goal)
    db.flush()
    return goal


@router.put("/goals/{goal_id}", response_model=GoalItem)
def edit_goal(goal_id: UUID, data: GoalDraft, session: UserSession = Depends(require_csrf),
              db: Session = Depends(get_db)):
    goal = owned_record(db, StudyGoal, session.account_id, goal_id, lock=True)
    if data.target != goal.target and managing_run_id(db, session.account_id, goal.id):
        raise StudyConflict("La meta de un objetivo vinculado se basa en los hitos del plan.")
    update_goal(goal, data)
    return goal


@router.post("/goals/{goal_id}/actions", response_model=GoalItem)
def goal_action(goal_id: UUID, change: GoalAction, session: UserSession = Depends(require_csrf),
                db: Session = Depends(get_db)):
    goal = owned_record(db, StudyGoal, session.account_id, goal_id, lock=True)
    if managing_run_id(db, session.account_id, goal.id):
        raise StudyConflict("Registrá el avance y administrá el estado desde el plan vinculado.")
    apply_goal_action(db, goal, change)
    return goal


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    goal = owned_record(db, StudyGoal, session.account_id, goal_id, lock=True)
    if managing_run_id(db, session.account_id, goal.id):
        raise StudyConflict("Cerrá el intento antes de eliminar el objetivo asociado.")
    remove_activity(db, session.account_id, goal.id, "goal_completed")
    db.delete(goal)


@router.get("/reminders/due", response_model=list[ReminderItem])
def due(session: UserSession = Depends(get_passive_session), db: Session = Depends(get_db)):
    instant = datetime.now(UTC)
    latest = local_day(instant)
    reminders = db.scalars(reminders_for(session.account_id).where(
        StudyReminder.enabled.is_(True), StudyReminder.start_date <= latest,
        (StudyReminder.reading_run_id.is_(None)) | (StudyReminder.reading_run_id.in_(reminders_for_due_reading(latest))),
        (StudyReminder.frequency != "once") | (StudyReminder.start_date >= latest - timedelta(days=1)),
    ))
    return [reminder for reminder in reminders if reminder_due(reminder, instant)]


@router.get("/reminders", response_model=list[ReminderItem])
def list_reminders(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    return list(db.scalars(reminders_for(session.account_id)))


@router.post("/reminders", response_model=ReminderItem, status_code=201)
def create_reminder(data: ReminderDraft, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    reminder = StudyReminder(account_id=session.account_id, **data.model_dump())
    db.add(reminder)
    db.flush()
    return reminder


@router.put("/reminders/{reminder_id}", response_model=ReminderItem)
def edit_reminder(reminder_id: UUID, data: ReminderDraft, session: UserSession = Depends(require_csrf),
                  db: Session = Depends(get_db)):
    reminder = owned_record(db, StudyReminder, session.account_id, reminder_id, lock=True)
    for key, value in data.model_dump().items():
        setattr(reminder, key, value)
    return reminder


@router.delete("/reminders/{reminder_id}", status_code=204)
def delete_reminder(reminder_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    db.delete(owned_record(db, StudyReminder, session.account_id, reminder_id, lock=True))


def save_talk(db: Session, talk: StudyTalk, data: TalkDraft):
    reference_ids = {source.reference_id for source in data.sources if isinstance(source, TalkScripture)}
    if reference_ids:
        available = set(db.scalars(select(ScriptureReference.id).where(ScriptureReference.id.in_(reference_ids))))
        if available != reference_ids:
            raise InvalidStudyReference
    for field, value in data.model_dump(mode="json", exclude={"talk_date"}).items():
        setattr(talk, field, value)
    talk.talk_date = data.talk_date
    talk.updated_at = datetime.now(UTC)
    db.add(talk)
    db.flush()
    return talk


@router.get("/talks", response_model=list[TalkSummary])
def list_talks(offset: int = Query(0, ge=0, le=2_147_483_500), limit: int = Query(25, ge=1, le=50),
               session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    return db.execute(select(StudyTalk.id, StudyTalk.title, StudyTalk.talk_date)
                      .where(StudyTalk.account_id == session.account_id)
                      .order_by(StudyTalk.updated_at.desc(), StudyTalk.id.desc()).offset(offset).limit(limit)).mappings().all()


@router.post("/talks", response_model=TalkItem, status_code=201)
def create_talk(data: TalkDraft, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    return save_talk(db, StudyTalk(account_id=session.account_id), data)


@router.get("/talks/{talk_id}", response_model=TalkItem)
def read_talk(talk_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    return owned_record(db, StudyTalk, session.account_id, talk_id)


@router.put("/talks/{talk_id}", response_model=TalkItem)
def edit_talk(talk_id: UUID, data: TalkDraft, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    return save_talk(db, owned_record(db, StudyTalk, session.account_id, talk_id, lock=True), data)


@router.delete("/talks/{talk_id}", status_code=204)
def delete_talk(talk_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    db.delete(owned_record(db, StudyTalk, session.account_id, talk_id, lock=True))
