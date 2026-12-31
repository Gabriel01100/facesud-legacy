from collections import defaultdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.study.schemas import EntryDraft, EntryItem, GoalAction, GoalDraft
from app.models.scripture import ScriptureCollection, ScriptureReference
from app.models.study import StudyEntry, StudyEntryCollection, StudyEntryReference, StudyGoal, StudyReminder
from app.spiritual.catalog import PILOT_ZONE, local_day
from app.study.activity import record_activity


class StudyNotFound(Exception):
    pass


class StudyConflict(Exception):
    pass


class InvalidStudyReference(Exception):
    pass


def owned_record(db: Session, model, account_id: UUID, record_id: UUID, *, lock: bool = False):
    query = select(model).where(model.account_id == account_id, model.id == record_id)
    record = db.scalar(query.with_for_update() if lock else query)
    if record is None:
        raise StudyNotFound
    return record


def entries_for(account_id: UUID, kind: str):
    return select(StudyEntry).where(StudyEntry.account_id == account_id, StudyEntry.kind == kind)


def search_entries(db: Session, account_id: UUID, criteria, limit: int):
    query = entries_for(account_id, criteria.kind)
    if criteria.text:
        query = query.where(or_(
            StudyEntry.title.icontains(criteria.text, autoescape=True),
            StudyEntry.body.icontains(criteria.text, autoescape=True),
            StudyEntry.conclusion.icontains(criteria.text, autoescape=True),
        ))
    if criteria.reference_id is not None:
        linked = select(StudyEntryReference.entry_id).where(StudyEntryReference.reference_id == criteria.reference_id)
        query = query.where(or_(StudyEntry.note_reference_id == criteria.reference_id, StudyEntry.id.in_(linked)))
    if criteria.collection_id is not None:
        owned_record(db, ScriptureCollection, account_id, criteria.collection_id)
        linked = select(StudyEntryCollection.entry_id).where(StudyEntryCollection.collection_id == criteria.collection_id)
        query = query.where(StudyEntry.id.in_(linked))
    order = (StudyEntry.created_at.asc(), StudyEntry.id.asc()) if criteria.order == "oldest" else (
        StudyEntry.created_at.desc(), StudyEntry.id.desc(),
    )
    return list(db.scalars(query.order_by(*order).offset(criteria.offset).limit(limit)))


def _journal_date_title(created_at: datetime) -> str:
    return local_day(as_utc(created_at)).strftime("%d/%m/%Y")


def serialize_entries(db: Session, entries: list[StudyEntry]):
    if not entries:
        return []
    ids = [entry.id for entry in entries]
    references, collections = defaultdict(list), defaultdict(list)
    for entry_id, reference_id in db.execute(select(StudyEntryReference.entry_id, StudyEntryReference.reference_id)
                                            .where(StudyEntryReference.entry_id.in_(ids))
                                            .order_by(StudyEntryReference.reference_id)):
        references[entry_id].append(reference_id)
    for entry_id, collection_id in db.execute(select(StudyEntryCollection.entry_id, StudyEntryCollection.collection_id)
                                             .where(StudyEntryCollection.entry_id.in_(ids))
                                             .order_by(StudyEntryCollection.collection_id)):
        collections[entry_id].append(collection_id)
    return [EntryItem(
        id=entry.id, kind=entry.kind, body=entry.body, conclusion=entry.conclusion,
        title=entry.title or (_journal_date_title(entry.created_at) if entry.kind == "journal" else ""),
        question_status=entry.question_status, created_at=as_utc(entry.created_at), updated_at=as_utc(entry.updated_at),
        reference_ids=[entry.note_reference_id] if entry.note_reference_id is not None else references[entry.id],
        collection_ids=collections[entry.id],
    ) for entry in entries]


def as_utc(instant: datetime):
    return instant.replace(tzinfo=UTC) if instant.tzinfo is None else instant


def save_entry(db: Session, account_id: UUID, draft: EntryDraft, entry: StudyEntry | None = None):
    if draft.reference_ids:
        found = set(db.scalars(select(ScriptureReference.id).where(ScriptureReference.id.in_(draft.reference_ids))))
        if found != set(draft.reference_ids):
            raise InvalidStudyReference
    if draft.collection_ids:
        owned_ids = set(db.scalars(select(ScriptureCollection.id).where(
            ScriptureCollection.account_id == account_id, ScriptureCollection.id.in_(draft.collection_ids),
        ).order_by(ScriptureCollection.id).with_for_update()))
        if owned_ids != set(draft.collection_ids):
            raise StudyNotFound
    if entry is not None and entry.kind != draft.kind:
        raise StudyConflict("El tipo de registro no puede cambiar.")
    instant = datetime.now(UTC)
    created = entry is None
    if entry is None:
        entry = StudyEntry(account_id=account_id, kind=draft.kind, created_at=instant)
        db.add(entry)
    entry.title = draft.title or (_journal_date_title(entry.created_at) if draft.kind == "journal" else "")
    entry.body = draft.body
    entry.question_status = draft.question_status
    entry.conclusion = draft.conclusion
    entry.note_reference_id = draft.reference_ids[0] if draft.kind == "note" and draft.reference_ids else None
    entry.updated_at = instant
    db.flush()
    if not created:
        db.execute(delete(StudyEntryReference).where(StudyEntryReference.entry_id == entry.id))
        db.execute(delete(StudyEntryCollection).where(StudyEntryCollection.entry_id == entry.id))
    if draft.kind != "note":
        db.add_all(StudyEntryReference(entry_id=entry.id, reference_id=ref) for ref in draft.reference_ids)
    db.add_all(StudyEntryCollection(entry_id=entry.id, collection_id=item) for item in draft.collection_ids)
    db.flush()
    if created:
        record_activity(db, account_id, f"{entry.kind}_created", entry.id)
    return entry


def goals_for(account_id: UUID):
    return select(StudyGoal).where(StudyGoal.account_id == account_id).order_by(StudyGoal.created_at.desc(), StudyGoal.id.desc())


def update_goal(goal: StudyGoal, draft: GoalDraft):
    if (goal.status == "completed" and draft.target != goal.progress) or (
        goal.status != "completed" and draft.target <= goal.progress
    ):
        raise StudyConflict("La meta debe ser compatible con el progreso registrado.")
    for key, value in draft.model_dump().items():
        setattr(goal, key, value)


def apply_goal_action(db: Session, goal: StudyGoal, change: GoalAction):
    action = change.action
    if action == "advance":
        new_progress = min(goal.target, change.expected_progress + change.amount)
        if goal.progress == new_progress and new_progress > change.expected_progress:
            return
        if goal.progress != change.expected_progress:
            raise StudyConflict("El progreso cambió. Volvé a abrir el objetivo para registrar el avance.")
    if action == "pause" and goal.status == "active":
        goal.status = "paused"
    elif action == "resume" and goal.status == "paused":
        goal.status = "active"
    elif action in {"advance", "complete"} and goal.status == "active":
        goal.progress = goal.target if action == "complete" else new_progress
        if goal.progress == goal.target:
            goal.status = "completed"
            record_activity(db, goal.account_id, "goal_completed", goal.id)
    elif not ((action == "pause" and goal.status == "paused") or (action == "resume" and goal.status == "active")
              or (action == "complete" and goal.status == "completed")):
        raise StudyConflict("La acción no está disponible para el estado actual del objetivo.")


def reminders_for(account_id: UUID):
    return select(StudyReminder).where(StudyReminder.account_id == account_id).order_by(
        StudyReminder.start_date, StudyReminder.at_time, StudyReminder.id,
    )


def reminder_due(reminder: StudyReminder, instant: datetime) -> bool:
    local_now = instant.astimezone(PILOT_ZONE)
    if not reminder.enabled:
        return False
    for day in (local_now.date(), local_now.date() - timedelta(days=1)):
        distance = (day - reminder.start_date).days
        if distance < 0 or (reminder.frequency == "once" and distance != 0):
            continue
        if reminder.frequency == "weekly" and distance % 7 != 0:
            continue
        scheduled = datetime.combine(day, reminder.at_time, tzinfo=PILOT_ZONE)
        if scheduled <= local_now < scheduled + timedelta(hours=1):
            return True
    return False
