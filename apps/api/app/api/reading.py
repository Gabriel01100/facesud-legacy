from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, require_csrf
from app.api.study import StudyRoute
from app.core.database import get_db
from app.models.identity import UserSession
from app.models.reading import ReadingPlan, ReadingRun, ReadingStep
from app.models.study import StudyReminder
from app.reading.schemas import GoalLink, PlanDraft, PlanItem, RunAction, RunDetail, RunItem, RunStatus, StartRun, StepUpdate
from app.reading.service import (
    apply_run_action, find_plan, find_run, link_goal, locked_plan_ids, owned_runs, plan_item, run_item, save_plan,
    start_run, update_step, visible_plans,
)
from app.study.schemas import ReminderDraft
from app.study.service import StudyConflict, StudyNotFound

router = APIRouter(prefix="/api/v1/spiritual/reading", tags=["reading plans"], route_class=StudyRoute)


def _detail(db: Session, run: ReadingRun):
    reminder = db.scalar(select(StudyReminder).where(
        StudyReminder.account_id == run.account_id, StudyReminder.reading_run_id == run.id,
    ))
    return run_item(run, detail=True, reminder=reminder)


@router.get("/plans", response_model=list[PlanItem])
def plans(mine: bool = False, offset: int = Query(0, ge=0, le=2_147_483_500), limit: int = Query(20, ge=1, le=50),
          session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    query = visible_plans(session.account_id).where(
        ReadingPlan.owner_id == session.account_id if mine else ReadingPlan.owner_id.is_(None),
    ).order_by(ReadingPlan.title, ReadingPlan.id)
    rows = list(db.scalars(query.offset(offset).limit(limit)))
    locked = locked_plan_ids(db, [plan.id for plan in rows]) if mine else set()
    return [plan_item(plan, locked) for plan in rows]


@router.get("/plans/{plan_id}", response_model=PlanItem)
def plan_detail(plan_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    plan = find_plan(db, session.account_id, plan_id)
    return plan_item(plan, locked_plan_ids(db, [plan.id]) if plan.owner_id else set())


@router.post("/plans", response_model=PlanItem, status_code=201)
def create_plan(data: PlanDraft, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    return plan_item(save_plan(db, session.account_id, data), set())


@router.put("/plans/{plan_id}", response_model=PlanItem)
def edit_plan(plan_id: UUID, data: PlanDraft, session: UserSession = Depends(require_csrf),
              db: Session = Depends(get_db)):
    plan = find_plan(db, session.account_id, plan_id, lock=True)
    return plan_item(save_plan(db, session.account_id, data, plan), set())


@router.delete("/plans/{plan_id}", status_code=204)
def delete_plan(plan_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    plan = find_plan(db, session.account_id, plan_id, lock=True)
    if plan.owner_id != session.account_id:
        raise StudyNotFound
    if locked_plan_ids(db, [plan.id]):
        raise StudyConflict("Conservá la definición para consultar los intentos anteriores.")
    db.delete(plan)


@router.post("/plans/{plan_id}/start", response_model=RunDetail, status_code=201)
def begin(plan_id: UUID, data: StartRun, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    plan = find_plan(db, session.account_id, plan_id, lock=True)
    return _detail(db, start_run(db, session.account_id, plan, data.start_date))


@router.get("/runs", response_model=list[RunItem])
def runs(status: RunStatus | None = None, offset: int = Query(0, ge=0, le=2_147_483_500),
         limit: int = Query(20, ge=1, le=50),
         session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    query = owned_runs(session.account_id)
    if status:
        query = query.where(ReadingRun.status == status)
    return [run_item(run) for run in db.scalars(query.order_by(ReadingRun.created_at.desc(), ReadingRun.id.desc())
                                              .offset(offset).limit(limit))]


@router.get("/runs/{run_id}", response_model=RunDetail)
def read_run(run_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    return _detail(db, find_run(db, session.account_id, run_id))


@router.get("/steps/{step_id}/run", response_model=RunDetail)
def run_from_step(step_id: UUID, session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    run = db.scalar(owned_runs(session.account_id).join(ReadingStep, ReadingStep.run_id == ReadingRun.id)
                    .where(ReadingStep.id == step_id))
    if run is None:
        raise StudyNotFound
    return _detail(db, run)


@router.post("/runs/{run_id}/actions", response_model=RunDetail)
def change_status(run_id: UUID, data: RunAction, session: UserSession = Depends(require_csrf),
                  db: Session = Depends(get_db)):
    run = find_run(db, session.account_id, run_id, lock=True)
    apply_run_action(db, run, data.action)
    return _detail(db, run)


@router.post("/runs/{run_id}/restart", response_model=RunDetail, status_code=201)
def restart_run(run_id: UUID, data: StartRun, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    run = find_run(db, session.account_id, run_id)
    plan = find_plan(db, session.account_id, run.plan_id, lock=True)
    return _detail(db, start_run(db, session.account_id, plan, data.start_date, restart=run))


@router.put("/runs/{run_id}/steps/{step_id}", response_model=RunDetail)
def edit_step(run_id: UUID, step_id: UUID, data: StepUpdate, session: UserSession = Depends(require_csrf),
              db: Session = Depends(get_db)):
    run = find_run(db, session.account_id, run_id, lock=True)
    step = next((step for step in run.steps if step.id == step_id), None)
    if step is None:
        raise StudyNotFound
    update_step(db, run, step, data)
    return _detail(db, run)


@router.put("/runs/{run_id}/goal", response_model=RunDetail)
def attach_goal(run_id: UUID, data: GoalLink, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    run = find_run(db, session.account_id, run_id, lock=True)
    link_goal(db, run, data)
    return _detail(db, run)


@router.put("/runs/{run_id}/reminder", response_model=RunDetail)
def save_reminder(run_id: UUID, data: ReminderDraft, session: UserSession = Depends(require_csrf),
                  db: Session = Depends(get_db)):
    run = find_run(db, session.account_id, run_id, lock=True)
    if run.status not in ("active", "paused"):
        raise StudyConflict("El intento ya terminó.")
    reminder = db.scalar(select(StudyReminder).where(
        StudyReminder.account_id == session.account_id, StudyReminder.reading_run_id == run.id,
    ).with_for_update(of=StudyReminder))
    if reminder is None:
        reminder = StudyReminder(account_id=session.account_id, reading_run_id=run.id, **data.model_dump())
        db.add(reminder)
    else:
        for key, value in data.model_dump().items():
            setattr(reminder, key, value)
    db.flush()
    return run_item(run, detail=True, reminder=reminder)
