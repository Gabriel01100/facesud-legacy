from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from app.models.reading import (
    ReadingMilestone, ReadingMilestoneReference, ReadingPlan, ReadingRun, ReadingStep, ReadingStudiedReference,
)
from app.models.scripture import ScriptureReference
from app.models.study import StudyGoal, StudyReminder
from app.reading.schemas import GoalLink, MilestoneDraft, PlanDraft, PlanItem, RunDetail, RunItem, StepItem, StepUpdate
from app.spiritual.catalog import local_day
from app.study.activity import record_activity
from app.study.schemas import GoalAction
from app.study.service import InvalidStudyReference, StudyConflict, StudyNotFound, apply_goal_action, as_utc, owned_record

OPEN_STATES = ("active", "paused")


def visible_plans(account_id: UUID):
    return select(ReadingPlan).where(or_(ReadingPlan.owner_id.is_(None), ReadingPlan.owner_id == account_id))


def find_plan(db: Session, account_id: UUID, plan_id: UUID, *, lock=False):
    query = visible_plans(account_id).where(ReadingPlan.id == plan_id)
    plan = db.scalar(query.with_for_update(of=ReadingPlan) if lock else query)
    if plan is None:
        raise StudyNotFound
    return plan


def locked_plan_ids(db: Session, plan_ids: list[UUID]):
    return set(db.scalars(select(ReadingRun.plan_id).where(ReadingRun.plan_id.in_(plan_ids)).distinct()))


def plan_item(plan: ReadingPlan, locked: set[UUID]):
    return PlanItem(
        id=plan.id, category=plan.category, source_url=plan.source_url, editable=plan.owner_id is not None and plan.id not in locked,
        title=plan.title, description=plan.description, objective=plan.objective, estimated_days=plan.estimated_days,
        preferred_start=plan.preferred_start, frequency=plan.frequency,
        weekdays=[day for day in range(7) if plan.weekdays_mask & (1 << day)],
        milestones=[MilestoneDraft(
            title=item.title, description=item.description, day_offset=item.day_offset,
            reference_ids=[ref.reference_id for ref in item.references],
        ) for item in plan.milestones],
    )


def save_plan(db: Session, account_id: UUID, draft: PlanDraft, plan: ReadingPlan | None = None):
    refs = {ref for item in draft.milestones for ref in item.reference_ids}
    found = set(db.scalars(select(ScriptureReference.id).where(ScriptureReference.id.in_(refs))))
    if refs != found:
        raise InvalidStudyReference
    if plan is None:
        plan = ReadingPlan(owner_id=account_id, category="personal")
        db.add(plan)
    else:
        if plan.owner_id != account_id:
            raise StudyNotFound
        if locked_plan_ids(db, [plan.id]):
            raise StudyConflict("La definición queda fija después del primer inicio.")
        plan.milestones.clear()
        db.flush()
    for key, value in draft.model_dump(exclude={"milestones", "weekdays"}).items():
        setattr(plan, key, value)
    plan.weekdays_mask = sum(1 << day for day in draft.weekdays)
    plan.milestones = [ReadingMilestone(
        position=position, title=item.title, description=item.description, day_offset=item.day_offset,
        references=[ReadingMilestoneReference(reference_id=ref) for ref in sorted(item.reference_ids)],
    ) for position, item in enumerate(draft.milestones, 1)]
    db.flush()
    return plan


def schedule(plan: ReadingPlan, first: date) -> list[date]:
    """Convert a definition's cadence into dates, keeping them free from UTC offsets."""
    try:
        if plan.frequency == "custom":
            return [first + timedelta(days=step.day_offset) for step in plan.milestones]
        if plan.frequency in ("daily", "weekly"):
            interval = 1 if plan.frequency == "daily" else 7
            return [first + timedelta(days=index * interval) for index in range(len(plan.milestones))]
        result = []
        candidate = first
        while len(result) < len(plan.milestones):
            if plan.weekdays_mask & (1 << candidate.weekday()):
                result.append(candidate)
                if len(result) == len(plan.milestones):
                    break
            candidate += timedelta(days=1)
        return result
    except OverflowError:
        raise StudyConflict("El calendario supera el rango de fechas permitido.") from None


def owned_runs(account_id: UUID):
    return select(ReadingRun).where(ReadingRun.account_id == account_id)


def find_run(db: Session, account_id: UUID, run_id: UUID, *, lock=False):
    query = owned_runs(account_id).where(ReadingRun.id == run_id)
    run = db.scalar(query.with_for_update(of=ReadingRun) if lock else query)
    if run is None:
        raise StudyNotFound
    return run


def start_run(db: Session, account_id: UUID, plan: ReadingPlan, start_date: date | None,
              restart: ReadingRun | None = None):
    matching = owned_runs(account_id).where(ReadingRun.plan_id == plan.id)
    if restart is not None:
        existing = db.scalar(matching.where(ReadingRun.restart_of == restart.id))
        if existing is not None:
            return existing
        if restart.status in OPEN_STATES:
            raise StudyConflict("Cerrá el intento actual antes de reiniciar.")
    current = db.scalar(matching.where(ReadingRun.status.in_(OPEN_STATES)))
    if current is not None:
        if restart is not None:
            raise StudyConflict("Ya hay un intento activo o en pausa para este plan.")
        return current
    if restart is None:
        previous = db.scalar(matching.order_by(ReadingRun.created_at.desc(), ReadingRun.id.desc()).limit(1))
        if previous is not None:
            return previous
    instant = datetime.now(UTC)
    first = start_date or (plan.preferred_start if restart is None else None) or local_day(instant)
    if not plan.milestones:
        raise StudyConflict("Agregá al menos un hito para iniciar el plan.")
    dates = schedule(plan, first)
    run = ReadingRun(account_id=account_id, plan_id=plan.id, plan=plan,
                     restart_of=restart.id if restart else None, status="active", start_date=first, created_at=instant)
    run.steps = [ReadingStep(
        milestone=milestone, status="pending", scheduled_date=day, note="",
    ) for milestone, day in zip(plan.milestones, dates, strict=True)]
    db.add(run)
    db.flush()
    record_activity(db, account_id, "plan_started", run.id)
    return run


def apply_run_action(db: Session, run: ReadingRun, action: str):
    transitions = {
        "pause": ("active", "paused", "plan_paused"),
        "resume": ("paused", "active", "plan_resumed"),
        "cancel": (run.status if run.status in OPEN_STATES else "", "canceled", "plan_canceled"),
    }
    if action == "complete":
        if run.status == "completed":
            return
        raise StudyConflict("Completá todos los hitos para terminar este plan.")
    origin, target, activity = transitions[action]
    if run.status == target:
        return
    if run.status != origin:
        raise StudyConflict("Esta acción no está disponible para el estado actual.")
    run.status = target
    if target == "canceled":
        run.ended_at = datetime.now(UTC)
    record_activity(db, run.account_id, activity, run.id)


def update_step(db: Session, run: ReadingRun, step: ReadingStep, data: StepUpdate):
    if step.status == "completed" and data.status not in (None, "completed"):
        raise StudyConflict("Un hito completado conserva su progreso.")
    # A retried final submission may arrive after the attempt auto-completed.
    if run.status not in OPEN_STATES:
        if (run.status == "completed" and step.status == "completed" and data.status == "completed"
                and data.scheduled_date in (None, step.scheduled_date) and data.note in (None, step.note)
                and (data.studied_ids is None or set(data.studied_ids) == {item.reference_id for item in step.studied})):
            return
        raise StudyConflict("El intento finalizado se conserva como historial.")
    if run.status == "paused" and data.status not in (None, step.status):
        raise StudyConflict("Reanudá el plan para cambiar el avance.")
    if data.scheduled_date is not None and data.scheduled_date != step.scheduled_date:
        if data.scheduled_date < run.start_date or step.status == "completed":
            raise StudyConflict("Elegí una fecha posterior o igual al inicio para un hito pendiente.")
        step.scheduled_date = data.scheduled_date
    if data.studied_ids is not None:
        allowed = {item.reference_id for item in step.milestone.references}
        if not set(data.studied_ids) <= allowed:
            raise InvalidStudyReference
        current = {item.reference_id: item for item in step.studied}
        step.studied = [current.get(ref) or ReadingStudiedReference(reference_id=ref) for ref in sorted(data.studied_ids)]
    if data.note is not None:
        step.note = data.note
    if data.status in (None, step.status):
        return
    instant = datetime.now(UTC)
    step.status = data.status
    if data.status in ("in_progress", "completed") and step.started_at is None:
        step.started_at = instant
    if data.status == "completed":
        step.completed_at = instant
        if data.studied_ids is None:
            current = {item.reference_id: item for item in step.studied}
            step.studied = [current.get(item.reference_id) or ReadingStudiedReference(reference_id=item.reference_id)
                            for item in step.milestone.references]
        if run.goal_id is not None:
            goal = owned_record(db, StudyGoal, run.account_id, run.goal_id, lock=True)
            apply_goal_action(db, goal, GoalAction(action="advance", amount=1, expected_progress=goal.progress))
        record_activity(db, run.account_id, "milestone_completed", step.id)
        if all(item.status == "completed" for item in run.steps):
            run.status = "completed"
            run.ended_at = instant
            record_activity(db, run.account_id, "plan_completed", run.id)


def goal_run_links(db: Session, account_id: UUID, goal_ids: list[UUID]):
    return dict(db.execute(select(ReadingRun.goal_id, ReadingRun.id).where(
        ReadingRun.account_id == account_id, ReadingRun.goal_id.in_(goal_ids),
    )).all()) if goal_ids else {}


def managing_run_id(db: Session, account_id: UUID, goal_id: UUID):
    return db.scalar(select(ReadingRun.id).where(
        ReadingRun.goal_id == goal_id, ReadingRun.account_id == account_id, ReadingRun.status.in_(OPEN_STATES),
    ))


def link_goal(db: Session, run: ReadingRun, data: GoalLink):
    if run.goal_id is not None:
        if data.goal_id is None or data.goal_id == run.goal_id:
            return
        raise StudyConflict("Este intento ya tiene un objetivo asociado.")
    if run.status not in OPEN_STATES:
        raise StudyConflict("Solo un intento activo o en pausa puede vincularse a un objetivo.")
    total = len(run.steps)
    if data.goal_id is None:
        goal = StudyGoal(account_id=run.account_id, title=run.plan.title, description=run.plan.objective,
                         start_date=run.start_date, target_date=max(step.scheduled_date for step in run.steps),
                         frequency=run.plan.frequency if run.plan.frequency in ("daily", "weekly") else "none",
                         target=total, progress=0, status="active", created_at=datetime.now(UTC))
        db.add(goal)
        db.flush()
    else:
        goal = owned_record(db, StudyGoal, run.account_id, data.goal_id, lock=True)
        linked = db.scalar(select(exists().where(ReadingRun.goal_id == goal.id)))
        if linked or goal.status != "active" or goal.progress != 0 or goal.target != total:
            raise StudyConflict("Elegí un objetivo activo, sin avance, con la misma cantidad de hitos y sin otro plan.")
    completed = sum(step.status == "completed" for step in run.steps)
    if completed:
        apply_goal_action(db, goal, GoalAction(action="advance", amount=completed, expected_progress=0))
    run.goal_id = goal.id


def reminders_for_due_reading(today: date):
    return select(ReadingRun.id).where(
        ReadingRun.status == "active",
        exists().where(ReadingStep.run_id == ReadingRun.id, ReadingStep.status != "completed",
                       ReadingStep.scheduled_date <= today + timedelta(days=1)),
    )


def run_item(run: ReadingRun, *, detail: bool = False, reminder: StudyReminder | None = None):
    today = local_day(datetime.now(UTC))
    steps = sorted(run.steps, key=lambda step: step.milestone.position)
    items = [StepItem(
        id=step.id, position=step.milestone.position, title=step.milestone.title, description=step.milestone.description,
        reference_ids=[item.reference_id for item in step.milestone.references],
        studied_ids=[item.reference_id for item in step.studied], status=step.status, scheduled_date=step.scheduled_date,
        started_at=as_utc(step.started_at) if step.started_at is not None else None,
        completed_at=as_utc(step.completed_at) if step.completed_at is not None else None,
        overdue=run.status == "active" and step.status != "completed" and step.scheduled_date < today, note=step.note,
    ) for step in steps]
    pending = sorted((item for item in items if item.status != "completed"), key=lambda item: (item.scheduled_date, item.position))
    completed = [item for item in items if item.status == "completed"]
    summary = RunItem(
        id=run.id, plan_id=run.plan_id, title=run.plan.title, description=run.plan.description, objective=run.plan.objective,
        status=run.status, start_date=run.start_date, estimated_end=max(item.scheduled_date for item in items),
        ended_at=run.ended_at, completed_count=len(completed), total=len(items),
        next_step=pending[0] if pending and run.status in OPEN_STATES else None,
        last_completed=max(completed, key=lambda item: item.completed_at) if completed else None,
        goal_id=run.goal_id, restart_of=run.restart_of,
    )
    if detail:
        return RunDetail(**summary.model_dump(), steps=items, reminder=reminder)
    return summary
