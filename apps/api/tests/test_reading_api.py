from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.reading import ReadingMilestone, ReadingMilestoneReference, ReadingPlan
from app.reading.service import schedule
from app.spiritual.catalog import local_day
from tests.test_spiritual_api import accounts, headers

reading_accounts = accounts
READING = "/api/v1/spiritual/reading"
STUDY = "/api/v1/spiritual/study"
SPIRITUAL = "/api/v1/spiritual"


def draft(**changes):
    return {
        "title": "Plan privado", "description": "Descripción", "objective": "Estudiar tres pasajes",
        "estimated_days": 7, "frequency": "daily", "milestones": [
            {"title": "Primer hito", "reference_ids": [1, 2]},
            {"title": "Segundo hito", "reference_ids": [3]},
        ], **changes,
    }


def create(client, auth, **changes):
    response = client.post(f"{READING}/plans", json=draft(**changes), headers=auth)
    assert response.status_code == 201, response.text
    return response.json()


def begin(client, auth, plan_id, **details):
    response = client.post(f"{READING}/plans/{plan_id}/start", json=details, headers=auth)
    assert response.status_code == 201, response.text
    return response.json()


def test_catalog_drafts_permissions_and_reordering(reading_accounts):
    (owner, other, anonymous), emails, _, engine = reading_accounts
    assert anonymous.get(f"{READING}/plans").status_code == 401
    auth, other_auth = headers(owner, emails[0]), headers(other, emails[1])
    with Session(engine) as db:
        catalog = ReadingPlan(category="official", source_url="https://www.churchofjesuschrist.org/study/scriptures",
                              title="Catálogo de prueba", description="", objective="", estimated_days=1,
                              frequency="daily", weekdays_mask=0, milestones=[
                                  ReadingMilestone(position=1, title="Prueba", description="", day_offset=0,
                                                   references=[ReadingMilestoneReference(reference_id=1)]),
                              ])
        db.add(catalog)
        db.commit()
        catalog_id = str(catalog.id)
    assert other.get(f"{READING}/plans").json()[0]["category"] == "official"
    assert not owner.get(f"{READING}/plans/{catalog_id}").json()["editable"]
    assert owner.put(f"{READING}/plans/{catalog_id}", json=draft(), headers=auth).status_code == 404
    assert owner.post(f"{READING}/plans", json=draft()).status_code == 403
    assert owner.post(f"{READING}/plans", json=draft(category="official"), headers=auth).status_code == 422
    assert owner.post(f"{READING}/plans", json=draft(milestones=[{
        "title": "Error", "reference_ids": [999],
    }]), headers=auth).status_code == 422
    plan = create(owner, auth)
    path = f"{READING}/plans/{plan['id']}"
    assert owner.get(f"{READING}/plans?mine=true").json() == [plan]
    assert other.get(f"{READING}/plans?mine=true").json() == []
    assert other.get(path).status_code == 404
    assert other.put(path, json=draft(), headers=other_auth).status_code == 404
    assert other.post(f"{path}/start", json={}, headers=other_auth).status_code == 404
    ordered = draft()["milestones"][::-1]
    edited = owner.put(path, json=draft(milestones=ordered), headers=auth)
    assert edited.status_code == 200, edited.text
    assert [step["title"] for step in edited.json()["milestones"]] == ["Segundo hito", "Primer hito"]
    assert owner.get(path).headers["cache-control"] == "no-store"
    assert "cookie" in {field.strip().lower() for field in owner.get(path).headers["vary"].split(",")}
    assert owner.delete(path, headers=auth).status_code == 204


def test_plan_drafts_can_omit_or_remove_milestones(reading_accounts):
    (owner, _, _), emails, _, _ = reading_accounts
    auth = headers(owner, emails[0])
    payload = draft(frequency="custom")
    del payload["milestones"]
    created = owner.post(f"{READING}/plans", json=payload, headers=auth)
    assert created.status_code == 201 and created.json()["milestones"] == []
    path = f"{READING}/plans/{created.json()['id']}"
    blocked = owner.post(f"{path}/start", json={}, headers=auth)
    assert blocked.status_code == 409 and "hito" in blocked.json()["detail"]
    assert owner.get(f"{READING}/runs").json() == []

    steps = [draft()["milestones"][0]]
    assert owner.put(path, json={**payload, "milestones": steps}, headers=auth).status_code == 200
    assert owner.put(path, json={**payload, "milestones": []}, headers=auth).json()["milestones"] == []
    assert owner.put(path, json={**payload, "milestones": steps}, headers=auth).status_code == 200
    assert begin(owner, auth, created.json()["id"])["total"] == 1


def test_attempt_calendar_progress_and_restart(reading_accounts):
    (owner, other, _), emails, _, _ = reading_accounts
    auth, other_auth = headers(owner, emails[0]), headers(other, emails[1])
    plan = create(owner, auth, frequency="weekdays", weekdays=[0, 4])
    run = begin(owner, auth, plan["id"], start_date="2026-12-05")
    path = f"{READING}/runs/{run['id']}"
    assert begin(owner, auth, plan["id"], start_date="2026-12-06")["id"] == run["id"]
    early = begin(other, other_auth, create(other, other_auth)["id"])
    assert [step["scheduled_date"] for step in run["steps"]] == ["2026-12-07", "2026-12-11"]
    assert run["estimated_end"] == "2026-12-11"
    assert owner.put(f"{READING}/plans/{plan['id']}", json=draft(), headers=auth).status_code == 409
    assert other.get(path).status_code == 404
    step_id, second_id = [step["id"] for step in run["steps"]]
    step = f"{path}/steps/{step_id}"
    assert other.get(f"{READING}/steps/{step_id}/run").status_code == 404
    assert owner.put(f"{path}/steps/{early['steps'][0]['id']}", json={"note": "Ajena"}, headers=auth).status_code == 404
    assert other.put(step, json={"status": "completed"}, headers=other_auth).status_code == 404
    assert owner.put(step, json={"status": "completed", "completed_count": 99}, headers=auth).status_code == 422
    assert owner.put(step, json={"studied_ids": [3]}, headers=auth).status_code == 422
    assert owner.put(step, json={"scheduled_date": "2026-12-01"}, headers=auth).status_code == 409
    assert owner.put(step, json={"scheduled_date": "2026-12-12", "status": "in_progress"}, headers=auth).json()["next_step"]["id"] == second_id
    assert owner.post(f"{path}/actions", json={"action": "pause"}, headers=auth).json()["status"] == "paused"
    assert owner.put(step, json={"status": "completed"}, headers=auth).status_code == 409
    assert owner.post(f"{path}/restart", json={}, headers=auth).status_code == 409
    assert owner.post(f"{path}/actions", json={"action": "resume"}, headers=auth).json()["status"] == "active"

    payload = {"status": "completed", "note": "Mi nota", "studied_ids": [1]}
    first = owner.put(step, json=payload, headers=auth)
    assert first.status_code == 200, first.text
    assert first.json()["completed_count"] == 1
    assert first.json()["steps"][0]["studied_ids"] == [1]
    assert owner.put(step, json=payload, headers=auth).json()["completed_count"] == 1
    assert owner.put(step, json={"status": "pending"}, headers=auth).status_code == 409
    assert owner.post(f"{path}/actions", json={"action": "complete"}, headers=auth).status_code == 409
    end = owner.put(f"{path}/steps/{second_id}", json={"status": "completed"}, headers=auth)
    assert end.json()["status"] == "completed"
    assert end.json()["completed_count"] == 2
    assert owner.put(f"{path}/steps/{second_id}", json={"status": "completed"}, headers=auth).status_code == 200
    assert begin(owner, auth, plan["id"])["id"] == run["id"]
    assert owner.get(f"{READING}/steps/{step_id}/run").json()["id"] == run["id"]
    history = owner.get(f"{STUDY}/history").json()
    assert len([row for row in history if row["kind"] == "milestone_completed"]) == 2
    assert {"plan_started", "plan_paused", "plan_resumed", "plan_completed"} <= {row["kind"] for row in history}
    assert "Mi nota" not in str(history)
    assert other.get(f"{STUDY}/history?kind=milestone_completed").json() == []

    restarted = owner.post(f"{path}/restart", json={"start_date": "2026-12-14"}, headers=auth).json()
    assert restarted["id"] != run["id"] and restarted["restart_of"] == run["id"]
    assert owner.post(f"{path}/restart", json={}, headers=auth).json()["id"] == restarted["id"]
    assert restarted["completed_count"] == 0
    assert owner.get(path).json()["steps"][0]["note"] == "Mi nota"
    assert owner.post(f"{READING}/runs/{restarted['id']}/actions", json={"action": "cancel"}, headers=auth).json()["status"] == "canceled"
    assert len(owner.get(f"{READING}/runs?status=canceled").json()) == 1


def test_goal_sync_reminders_and_reference_integration(reading_accounts, monkeypatch):
    (owner, other, _), emails, _, _ = reading_accounts
    auth, other_auth = headers(owner, emails[0]), headers(other, emails[1])
    today = local_day(datetime.now(UTC))
    plan = create(owner, auth)
    run = begin(owner, auth, plan["id"], start_date=(today - timedelta(days=2)).isoformat())
    path = f"{READING}/runs/{run['id']}"
    assert run["steps"][0]["overdue"]
    assert owner.put(f"{path}/goal", json={"goal_id": str(uuid4())}, headers=auth).status_code == 404
    created = owner.post(f"{STUDY}/goals", json={"title": "Meta de prueba", "target": 2, "start_date": today.isoformat()}, headers=auth).json()
    goal_id = created["id"]
    assert owner.put(f"{path}/goal", json={"goal_id": goal_id}, headers=auth).json()["goal_id"] == goal_id
    assert owner.post(f"{STUDY}/goals/{goal_id}/actions", json={"action": "complete"}, headers=auth).status_code == 409

    from app.api import study
    fixed = datetime.combine(today, datetime.strptime("15:05", "%H:%M").time(), tzinfo=UTC)
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed if tz else fixed.replace(tzinfo=None)
    monkeypatch.setattr(study, "datetime", Clock)
    reminder_data = {"title": "Lectura pendiente", "start_date": today.isoformat(), "frequency": "daily", "at_time": "12:00"}
    reminder = owner.put(f"{path}/reminder", json=reminder_data, headers=auth)
    assert reminder.status_code == 200, reminder.text
    assert reminder.json()["reminder"]["reading_run_id"] == run["id"]
    assert owner.get(f"{STUDY}/reminders/due").json()[0]["reading_run_id"] == run["id"]
    assert other.get(f"{STUDY}/reminders/due").json() == []
    assert other.put(f"{path}/reminder", json=reminder_data, headers=other_auth).status_code == 404
    owner.post(f"{path}/actions", json={"action": "pause"}, headers=auth)
    assert owner.get(f"{STUDY}/reminders/due").json() == []
    owner.post(f"{path}/actions", json={"action": "resume"}, headers=auth)

    assert owner.put(f"{SPIRITUAL}/favorites/1", headers=auth).status_code == 204
    collection = owner.post(f"{SPIRITUAL}/collections", json={"name": "Lecturas"}, headers=auth).json()
    assert owner.put(f"{SPIRITUAL}/collections/{collection['id']}/references/1", headers=auth).status_code == 204
    assert owner.post(f"{STUDY}/entries", json={"kind": "note", "body": "Nota", "reference_ids": [1]}, headers=auth).status_code == 201
    first_step, second = [step["id"] for step in run["steps"]]
    for _ in range(2):
        assert owner.put(f"{path}/steps/{first_step}", json={"status": "completed"}, headers=auth).status_code == 200
    assert owner.get(f"{STUDY}/goals/{goal_id}").json()["progress"] == 1
    assert owner.put(f"{path}/steps/{second}", json={"status": "completed"}, headers=auth).json()["status"] == "completed"
    goal = owner.get(f"{STUDY}/goals/{goal_id}").json()
    assert goal["progress"] == 2 and goal["status"] == "completed"
    assert owner.get(f"{STUDY}/reminders/due").json() == []


def test_schedule_daily_weekly_custom_and_local_cutover():
    plan = ReadingPlan(frequency="weekly", milestones=[ReadingMilestone(day_offset=0), ReadingMilestone(day_offset=2)])
    first = date(2026, 12, 5)
    assert schedule(plan, first) == [first, date(2026, 12, 12)]
    plan.frequency = "daily"
    assert schedule(plan, first) == [first, date(2026, 12, 6)]
    plan.frequency = "custom"
    assert schedule(plan, first) == [first, date(2026, 12, 7)]
    assert local_day(datetime(2026, 12, 5, 2, 59, tzinfo=UTC)) == date(2026, 12, 4)
    assert local_day(datetime(2026, 12, 5, 3, 0, tzinfo=UTC)) == first
