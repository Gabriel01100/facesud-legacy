from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.community import CommunitySector, MembershipStatus, OrganizationUnit, UnitMembership, UnitType
from app.models.profile import UserProfile
from tests import test_spiritual_api
from tests.test_spiritual_api import headers

accounts = test_spiritual_api.accounts
COMMUNITY = "/api/v1/community"
TALKS = "/api/v1/spiritual/study/talks"


def community_sectors(engine, ids):
    with Session(engine) as db:
        unit = OrganizationUnit(name="Unidad de prueba", unit_type=UnitType.BRANCH, country_code="AR")
        db.add(unit)
        db.flush()
        for index, account_id in enumerate(ids):
            db.add(UnitMembership(account_id=account_id, unit_id=unit.id, status=MembershipStatus.APPROVED))
            db.add(UserProfile(account_id=account_id, display_name=f"Persona {index}", username=f"persona{index}"))
        sectors = [CommunitySector(unit_id=unit.id, name=name, name_key=name.lower(), description="") for name in ("Primaria", "Jóvenes")]
        db.add_all(sectors)
        db.flush()
        result = unit.id, [sector.id for sector in sectors]
        db.commit()
        return result


def test_class_topics_require_the_exact_sector_and_revocation_takes_effect(accounts, monkeypatch):
    (reviewer, primary_member, youth_member), emails, ids, engine = accounts
    reviewer_auth, primary_auth, youth_auth = [
        headers(client, email) for client, email in zip((reviewer, primary_member, youth_member), emails)
    ]
    monkeypatch.setattr(settings, "community_reviewer_emails", emails[0])
    unit_id, sectors = community_sectors(engine, ids)
    primary, youth = [f"{COMMUNITY}/units/{unit_id}/sectors/{sector_id}/classes" for sector_id in sectors]
    draft = {"title": "La caridad", "class_date": "2026-12-20", "body": "Preparar una pregunta."}

    assert reviewer.get(primary).status_code == 403
    assert primary_member.get(primary).status_code == 403
    assert youth_member.post(f"{primary}/members", json={"username": "persona2"}, headers=youth_auth).status_code == 403
    assert reviewer.post(f"{primary}/members", json={"username": "@persona1"}, headers=reviewer_auth).status_code == 204
    assert reviewer.post(f"{youth}/members", json={"username": "persona2"}, headers=reviewer_auth).status_code == 204
    assert primary_member.post(primary, json=draft).status_code == 403
    created = primary_member.post(primary, json=draft, headers=primary_auth)
    assert created.status_code == 201, created.text
    assert created.json()["is_mine"] and created.json()["author"] == "Persona 1 · @persona1"
    response = primary_member.get(primary)
    assert response.json() == [created.json()]
    assert response.headers["Cache-Control"] == "no-store"
    assert youth_member.get(youth).json() == []
    assert youth_member.get(primary).status_code == 403
    assert youth_member.delete(f"{youth}/{created.json()['id']}", headers=youth_auth).status_code == 404
    assert reviewer.delete(f"{primary}/members/{ids[1]}", headers=reviewer_auth).status_code == 204
    assert primary_member.get(primary).status_code == 403


def test_private_talk_with_ordered_noted_sources(accounts):
    (owner, other, _), emails, _, _ = accounts
    owner_auth, other_auth = headers(owner, emails[0]), headers(other, emails[1])
    draft = {
        "title": "Servicio", "talk_date": "2026-12-20", "thoughts": "Ideas privadas", "body": "El discurso.",
        "sources": [
            {"kind": "scripture", "reference_id": 1, "note": "Primero"},
            {"kind": "resource", "title": "Conferencia", "note": "Segundo",
             "url": "https://www.churchofjesuschrist.org/study/general-conference?lang=spa"},
        ],
    }
    assert owner.post(TALKS, json=draft).status_code == 403
    bad = {**draft, "sources": [{**draft["sources"][1], "url": "https://churchofjesuschrist.org.example.com/study"}]}
    invalid = owner.post(TALKS, json=bad, headers=owner_auth)
    assert invalid.status_code == 422 and "Ideas privadas" not in invalid.text
    created = owner.post(TALKS, json=draft, headers=owner_auth)
    assert created.status_code == 201, created.text
    talk_id = created.json()["id"]
    path = f"{TALKS}/{talk_id}"
    assert owner.get(TALKS).json() == [{"id": talk_id, "title": draft["title"], "talk_date": draft["talk_date"]}]
    assert other.get(TALKS).json() == []
    assert other.get(path).status_code == 404
    assert other.put(path, json=draft, headers=other_auth).status_code == 404
    assert other.delete(path, headers=other_auth).status_code == 404
    assert owner.get(path).json()["sources"] == draft["sources"]
    edited = owner.put(path, json={**draft, "sources": draft["sources"][::-1]}, headers=owner_auth)
    assert edited.status_code == 200
    assert edited.json()["sources"] == draft["sources"][::-1]
    assert owner.delete(path, headers=owner_auth).status_code == 204


def test_activity_only_lists_shared_acceptances(accounts, monkeypatch):
    (reviewer, member, outsider), emails, ids, engine = accounts
    reviewer_auth, member_auth, _ = [
        headers(client, email) for client, email in zip((reviewer, member, outsider), emails)
    ]
    monkeypatch.setattr(settings, "community_reviewer_emails", emails[0])
    unit_id, _ = community_sectors(engine, ids[:2])
    calendar = f"{COMMUNITY}/units/{unit_id}/events"
    draft = {"title": "Actividad", "event_type": "Reunión", "presiding_authority": "Presidencia",
             "starts_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()}
    event = reviewer.post(calendar, json=draft, headers=reviewer_auth)
    assert event.status_code == 201, event.text
    response = f"{COMMUNITY}/events/{event.json()['id']}/response"

    preference = {"attendance": "accepted", "reminder_enabled": True}
    assert member.put(response, json=preference, headers=member_auth).status_code == 200
    assert reviewer.get(calendar).json()[0]["accepted_names"] == []
    shared = member.put(response, json={**preference, "share_attendance": True}, headers=member_auth)
    assert shared.json()["accepted_names"] == ["Persona 1 · @persona1"]
    assert reviewer.get(calendar).json()[0]["accepted_names"] == ["Persona 1 · @persona1"]
    assert outsider.get(calendar).status_code == 404
    assert member.put(response, json={**preference, "attendance": "declined", "share_attendance": True},
                      headers=member_auth).json()["accepted_names"] == []
