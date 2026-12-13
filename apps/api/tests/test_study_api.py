from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.study import StudyEntry, StudyReminder
from app.spiritual.catalog import local_day
from app.study.service import reminder_due
from tests.test_spiritual_api import accounts
from tests.test_spiritual_api import headers

STUDY = "/api/v1/spiritual/study"
SPIRITUAL = "/api/v1/spiritual"
study_accounts = accounts


def test_private_entries_search_and_collections(study_accounts, monkeypatch):
    (owner, friend, admin), emails, ids, _ = study_accounts
    auth = headers(owner, emails[0])
    other = headers(friend, emails[1])
    moderator = headers(admin, emails[2])
    monkeypatch.setattr(settings, "personal_moderator_accounts", {ids[2]})
    collection = owner.post(f"{SPIRITUAL}/collections", json={"name": "Estudio"}, headers=auth).json()
    foreign = friend.post(f"{SPIRITUAL}/collections", json={"name": "Ajena"}, headers=other).json()
    body = "<img src=x onerror=alert(1)> reflexión privada 50%"
    draft = {"kind": "journal", "title": "Diario", "body": body, "reference_ids": [1, 2],
             "collection_ids": [collection["id"]]}

    assert owner.post(f"{STUDY}/entries", json=draft).status_code == 403
    invalid = owner.post(f"{STUDY}/entries", json={**draft, "kind": "bad"}, headers=auth)
    assert invalid.status_code == 422 and body not in invalid.text
    assert owner.post(f"{STUDY}/entries", json={**draft, "body": "a\0b"}, headers=auth).status_code == 422
    assert owner.post(f"{STUDY}/entries", json={**draft, "collection_ids": [foreign["id"]]}, headers=auth).status_code == 404
    assert owner.post(f"{STUDY}/entries", json={**draft, "reference_ids": [999]}, headers=auth).status_code == 422
    created = owner.post(f"{STUDY}/entries", json=draft, headers=auth)
    assert created.status_code == 201, created.text
    item = created.json()
    assert "account_id" not in item and item["body"] == body
    assert item["created_at"] == item["updated_at"]
    path = f"{STUDY}/entries/{item['id']}"
    assert owner.get(path).json() == item
    assert owner.get(path).headers["cache-control"] == "no-store"
    assert "cookie" in {field.strip().lower() for field in owner.get(path).headers["vary"].split(",")}

    for client, token in [(friend, other), (admin, moderator)]:
        assert client.get(path).status_code == 404
        assert client.put(path, json=draft, headers=token).status_code == 404
        assert client.delete(path, headers=token).status_code == 404
        assert client.post(f"{STUDY}/entries/search", json={"kind": "journal"}, headers=token).json() == []
        assert client.get(f"{STUDY}/summary").json()["journal"] == []
    assert body not in admin.get("/api/v1/moderation/queue").text
    assert body not in friend.get("/api/v1/social/feed?friends_only=true").text
    assert body not in friend.get(f"/api/v1/profile/from-content/post/{uuid4()}").text

    second = owner.post(f"{STUDY}/entries", json={**draft, "body": "Otro registro"}, headers=auth).json()
    search = f"{STUDY}/entries/search"
    assert [e["id"] for e in owner.post(search, json={"kind": "journal", "order": "oldest"}, headers=auth).json()] == [item["id"], second["id"]]
    assert owner.post(search, json={"kind": "journal", "text": "50%", "reference_id": 2,
                                   "collection_id": collection["id"]}, headers=auth).json() == [item]
    assert owner.post(search, json={"kind": "journal", "text": "%_"}, headers=auth).json() == []

    edited = owner.put(path, json={**draft, "body": "Editado", "reference_ids": [2]}, headers=auth)
    assert edited.status_code == 200
    assert edited.json()["reference_ids"] == [2] and edited.json()["created_at"] == item["created_at"]
    assert edited.json()["updated_at"] > item["updated_at"]
    assert owner.delete(path, headers=auth).status_code == 204
    assert owner.get(path).status_code == 404
    assert not any(row["target_id"] == item["id"] for row in owner.get(f"{STUDY}/history").json())


def test_untitled_journal_uses_its_original_local_date(study_accounts, monkeypatch):
    (owner, _, _), emails, _, engine = study_accounts
    auth = headers(owner, emails[0])
    endpoint = f"{STUDY}/entries"

    class Clock(datetime):
        instant = datetime(2026, 12, 10, 1, 0, tzinfo=UTC)

        @classmethod
        def now(cls, tz=None):
            return cls.instant.astimezone(tz)

    monkeypatch.setattr("app.study.service.datetime", Clock)
    draft = {"kind": "journal", "body": "Reflexión del día"}
    response = owner.post(endpoint, json=draft, headers=auth)
    assert response.status_code == 201
    entry = response.json()
    assert entry["title"] == "09/12/2026"
    path = f"{endpoint}/{entry['id']}"
    with Session(engine) as db:
        db.get(StudyEntry, UUID(entry["id"])).title = ""
        db.commit()
    assert owner.get(path).json()["title"] == entry["title"]
    assert owner.get(f"{STUDY}/summary").json()["journal"][0]["title"] == entry["title"]

    Clock.instant += timedelta(days=1)
    titled = owner.put(path, json={**draft, "title": "Mi título"}, headers=auth).json()
    assert titled["title"] == "Mi título"
    reset = owner.put(path, json={**draft, "title": " "}, headers=auth).json()
    assert reset["title"] == entry["title"] and reset["created_at"] == entry["created_at"]


def test_quick_note_can_be_saved_without_scripture_and_stays_private(study_accounts):
    (owner, friend, _), emails, _, _ = study_accounts
    auth, other = headers(owner, emails[0]), headers(friend, emails[1])
    endpoint = f"{STUDY}/entries"
    draft = {"kind": "note", "body": "Una idea para mi estudio"}
    response = owner.post(endpoint, json=draft, headers=auth)
    assert response.status_code == 201
    note = response.json()
    assert note["reference_ids"] == []
    assert owner.post(f"{endpoint}/search", json={"kind": "note"}, headers=auth).json() == [note]
    assert owner.post(f"{endpoint}/search", json={"kind": "note", "reference_id": 1}, headers=auth).json() == []
    assert friend.post(f"{endpoint}/search", json={"kind": "note"}, headers=other).json() == []
    path = f"{endpoint}/{note['id']}"
    assert friend.get(path).status_code == 404
    assert owner.put(path, json={**draft, "reference_ids": [1]}, headers=auth).json()["reference_ids"] == [1]
    assert owner.put(path, json=draft, headers=auth).json()["reference_ids"] == []


def test_scripture_notes_and_personal_questions(study_accounts):
    (owner, friend, _), emails, _, _ = study_accounts
    auth, other = headers(owner, emails[0]), headers(friend, emails[1])
    endpoint = f"{STUDY}/entries"
    note = {"kind": "note", "body": "Una nota", "reference_ids": [1]}
    assert owner.post(endpoint, json={**note, "reference_ids": [1, 2]}, headers=auth).status_code == 422
    notes = [owner.post(endpoint, json=note, headers=auth).json() for _ in range(2)]
    search = {"kind": "note", "reference_id": 1}
    assert len(owner.post(f"{endpoint}/search", json=search, headers=auth).json()) == 2
    assert friend.post(f"{endpoint}/search", json=search, headers=other).json() == []
    note_url = f"{endpoint}/{notes[0]['id']}"
    assert friend.get(note_url).status_code == 404
    assert friend.put(note_url, json=note, headers=other).status_code == 404
    assert owner.put(note_url, json={**note, "reference_ids": [2]}, headers=auth).json()["reference_ids"] == [2]
    assert owner.delete(note_url, headers=auth).status_code == 204
    question = {"kind": "question", "body": "¿Qué puedo investigar?", "reference_ids": [1, 2]}
    created = owner.post(endpoint, json=question, headers=auth).json()
    path = f"{endpoint}/{created['id']}"
    assert created["question_status"] == "pending"
    assert owner.get(f"{STUDY}/summary").json()["questions"] == [created]
    answered = {**question, "question_status": "answered", "conclusion": "Mi conclusión"}
    assert friend.put(path, json=answered, headers=other).status_code == 404
    assert owner.put(path, json=answered, headers=auth).json()["conclusion"] == "Mi conclusión"
    assert owner.get(f"{STUDY}/summary").json()["questions"] == []
    assert owner.put(path, json={**question, "question_status": "pending"}, headers=auth).status_code == 200
    assert owner.delete(path, headers=auth).status_code == 204


def test_relevant_activity_is_deduplicated_and_filtered(study_accounts):
    (owner, friend, guest), emails, _, _ = study_accounts
    assert guest.get(f"{STUDY}/history").status_code == 401
    auth, other = headers(owner, emails[0]), headers(friend, emails[1])
    today = local_day(datetime.now(UTC))
    collection = owner.post(f"{SPIRITUAL}/collections", json={"name": "Tema"}, headers=auth).json()
    assert owner.put(f"{SPIRITUAL}/favorites/1", headers=auth).status_code == 204
    assert owner.put(f"{SPIRITUAL}/favorites/1", headers=auth).status_code == 204
    scripture = {"kind": "scripture", "reference_id": 1}
    for _ in range(2):
        assert owner.post(f"{STUDY}/visits", json=scripture, headers=auth).status_code == 204
    visit = {"kind": "collection", "collection_id": collection["id"]}
    assert friend.post(f"{STUDY}/visits", json=visit, headers=other).status_code == 404
    assert owner.post(f"{STUDY}/visits", json=visit, headers=auth).status_code == 204
    assert owner.put(f"{SPIRITUAL}/collections/{collection['id']}/references/1", headers=auth).status_code == 204
    rows = owner.get(f"{STUDY}/history", params={"start": today.isoformat(), "end": today.isoformat()}).json()
    assert {row["kind"] for row in rows} == {"favorite_saved", "scripture_opened", "collection_opened", "collection_updated"}
    assert len(rows) == 4
    assert len(owner.get(f"{STUDY}/history?kind=favorite_saved").json()) == 1
    assert friend.get(f"{STUDY}/history").json() == []
    assert owner.get(f"{STUDY}/history", params={"start": (today + timedelta(days=1)).isoformat()}).json() == []


def test_goal_state_machine_and_reminder_privacy(study_accounts):
    (owner, friend, _), emails, _, _ = study_accounts
    auth, other = headers(owner, emails[0]), headers(friend, emails[1])
    goals = f"{STUDY}/goals"
    draft = {"title": "Leer", "target": 3, "start_date": "2026-01-02", "frequency": "weekly"}
    assert owner.post(goals, json={**draft, "target_date": "2026-01-01"}, headers=auth).status_code == 422
    created = owner.post(goals, json=draft, headers=auth)
    assert created.status_code == 201, created.text
    goal = created.json()
    path = f"{goals}/{goal['id']}"
    assert friend.get(path).status_code == 404
    assert friend.post(f"{path}/actions", json={"action": "complete"}, headers=other).status_code == 404
    assert owner.put(path, json={**draft, "description": "Capítulos"}, headers=auth).json()["description"] == "Capítulos"
    assert owner.post(f"{path}/actions", json={"action": "pause"}, headers=auth).json()["status"] == "paused"
    advance = {"action": "advance", "amount": 1, "expected_progress": 0}
    assert owner.post(f"{path}/actions", json=advance, headers=auth).status_code == 409
    assert owner.post(f"{path}/actions", json={"action": "resume"}, headers=auth).json()["status"] == "active"
    assert owner.post(f"{path}/actions", json=advance, headers=auth).json()["progress"] == 1
    assert owner.post(f"{path}/actions", json=advance, headers=auth).json()["progress"] == 1
    assert owner.post(f"{path}/actions", json={"action": "complete"}, headers=auth).json()["status"] == "completed"
    assert owner.get(f"{STUDY}/history?kind=goal_completed").json()[0]["target_id"] == goal["id"]
    assert owner.delete(path, headers=auth).status_code == 204

    reminders = f"{STUDY}/reminders"
    reminder = {"title": "Leer", "start_date": "2026-01-01", "at_time": "18:00", "frequency": "weekly"}
    assert owner.post(reminders, json={**reminder, "at_time": "18:00Z"}, headers=auth).status_code == 422
    created = owner.post(reminders, json=reminder, headers=auth)
    assert created.status_code == 201, created.text
    path = f"{reminders}/{created.json()['id']}"
    assert friend.get(reminders).json() == []
    assert friend.get(f"{reminders}/due").json() == []
    assert friend.put(path, json=reminder, headers=other).status_code == 404
    assert friend.delete(path, headers=other).status_code == 404
    assert owner.put(path, json={**reminder, "enabled": False}, headers=auth).json()["enabled"] is False
    assert owner.delete(path, headers=auth).status_code == 204


def test_reminder_schedule_checks_window_and_weekday_across_midnight():
    reminder = StudyReminder(title="Leer", enabled=True, frequency="weekly", start_date=date(2026, 12, 4),
                             at_time=time(23, 45))
    assert not reminder_due(reminder, datetime(2026, 12, 5, 2, 44, tzinfo=UTC))
    assert reminder_due(reminder, datetime(2026, 12, 5, 3, 10, tzinfo=UTC))
    assert not reminder_due(reminder, datetime(2026, 12, 5, 3, 45, tzinfo=UTC))
    assert not reminder_due(reminder, datetime(2026, 12, 6, 3, 10, tzinfo=UTC))
    assert reminder_due(reminder, datetime(2026, 12, 12, 3, 10, tzinfo=UTC))
    reminder.frequency = "once"
    assert not reminder_due(reminder, datetime(2026, 12, 12, 3, 10, tzinfo=UTC))
