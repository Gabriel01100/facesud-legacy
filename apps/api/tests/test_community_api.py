import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import get_db
from app.identity.security import hash_password
from app.main import app
from app.models.base import Base
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus, UnitType
from app.models.identity import Account, AccountStatus, PasswordCredential


def build_clients():
    database_url = os.getenv("IDENTITY_TEST_DATABASE_URL")
    if database_url:
        engine = create_engine(database_url, pool_pre_ping=True)
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    else:
        engine = create_engine(
            "sqlite+pysqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)

    def override_get_db():
        with Session(engine, expire_on_commit=False) as db:
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), TestClient(app), engine


def seed_account(engine, email: str):
    with Session(engine) as db:
        account = Account(email_normalized=email, status=AccountStatus.ACTIVE)
        db.add(account)
        db.flush()
        db.add(PasswordCredential(account_id=account.id, password_hash=hash_password("a-long-test-password")))
        db.commit()
        return account.id


def login(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "a-long-test-password"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def cleanup(*clients, engine):
    app.dependency_overrides.clear()
    for client in clients:
        client.close()
    engine.dispose()


def test_community_requires_authentication_and_supports_request_review(monkeypatch):
    member, reviewer, engine = build_clients()
    try:
        member_id = seed_account(engine, "member@example.com")
        reviewer_id = seed_account(engine, "reviewer@example.com")
        monkeypatch.setattr(settings, "community_reviewer_emails", "reviewer@example.com")

        unauthenticated = member.get("/api/v1/community/membership/me")
        assert unauthenticated.status_code == 401
        assert unauthenticated.headers["cache-control"] == "no-store"

        reviewer_csrf = login(reviewer, "reviewer@example.com")
        unit_response = reviewer.post(
            "/api/v1/community/units",
            json={
                "name": "Rama Centro",
                "unit_type": "branch",
                "country_code": "AR",
                "locality": "San Juan Bautista",
                "administrative_area": "Buenos Aires",
            },
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": reviewer_csrf},
        )
        assert unit_response.status_code == 201
        unit_id = unit_response.json()["id"]

        member_csrf = login(member, "member@example.com")
        member_headers = {"Origin": "http://localhost:5173", "X-CSRF-Token": member_csrf}
        home = "/api/v1/social/home-feed"
        posts = "/api/v1/social/posts"
        community_post = {"body": "Mi primera publicación comunitaria", "audience": "community", "unit_id": unit_id}

        initial_feed = member.get(home)
        assert initial_feed.status_code == 200
        assert initial_feed.json()["can_publish"] is True
        assert member.post(posts, json=community_post, headers=member_headers).status_code == 403

        unauthorized_unit = member.post(
            "/api/v1/community/units",
            json={"name": "No autorizada", "unit_type": "branch", "country_code": "AR"},
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": member_csrf},
        )
        assert unauthorized_unit.status_code == 403

        request_response = member.post(
            "/api/v1/community/membership-requests",
            json={"unit_id": unit_id},
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": member_csrf},
        )
        assert request_response.status_code == 201
        assert request_response.json()["status"] == "pending"
        assert request_response.json()["provisional"] is True
        assert member.get(home).json()["can_publish"] is True
        assert member.post(posts, json=community_post, headers=member_headers).status_code == 403

        duplicate = member.post(
            "/api/v1/community/membership-requests",
            json={"unit_id": unit_id},
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": member_csrf},
        )
        assert duplicate.status_code == 409

        forbidden = member.get("/api/v1/community/review/requests")
        assert forbidden.status_code == 403

        unauthorized_decision = member.post(
            f"/api/v1/community/review/requests/{request_response.json()['id']}",
            json={"decision": "approved", "note": "No autorizado."},
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": member_csrf},
        )
        assert unauthorized_decision.status_code == 403

        queue = reviewer.get("/api/v1/community/review/requests")
        assert queue.status_code == 200
        assert len(queue.json()) == 1
        assert queue.json()[0]["account_reference"] == "member@example.com"

        decision = reviewer.post(
            f"/api/v1/community/review/requests/{request_response.json()['id']}",
            json={"decision": "approved", "note": "Vinculación revisada localmente."},
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": reviewer_csrf},
        )
        assert decision.status_code == 200
        assert decision.json()["status"] == "approved"
        assert decision.json()["provisional"] is True

        own = member.get("/api/v1/community/membership/me")
        assert own.status_code == 200
        assert own.json()[0]["status"] == "approved"

        assert member.get(home).json()["can_publish"] is True
        published = member.post(posts, json=community_post, headers=member_headers)
        assert published.status_code == 201
        assert member.get(home).json()["items"] == []
        assert member.get("/api/v1/social/feed").json()["items"][0]["id"] == published.json()["id"]

        profile = member.get("/api/v1/profile/me")
        assert profile.status_code == 200
        assert profile.json()["community_unit"] == {"name": "Rama Centro", "kind": "branch"}

        with Session(engine) as db:
            record = db.scalar(select(UnitMembership).where(UnitMembership.account_id == member_id))
            assert record is not None
            assert record.reviewer_account_id == reviewer_id
            assert record.review_note == "Vinculación revisada localmente."
    finally:
        cleanup(member, reviewer, engine=engine)


def test_community_rejects_requests_without_csrf():
    member, reviewer, engine = build_clients()
    try:
        seed_account(engine, "member@example.com")
        csrf = login(member, "member@example.com")
        response = member.post(
            "/api/v1/community/membership-requests",
            json={"unit_id": "00000000-0000-0000-0000-000000000000"},
            headers={"Origin": "http://localhost:5173"},
        )
        assert response.status_code == 403
        assert csrf
    finally:
        cleanup(member, reviewer, engine=engine)


def test_reviewer_cannot_approve_own_membership_request(monkeypatch):
    reviewer, unused_client, engine = build_clients()
    try:
        reviewer_id = seed_account(engine, "reviewer@example.com")
        monkeypatch.setattr(settings, "community_reviewer_emails", "reviewer@example.com")
        csrf = login(reviewer, "reviewer@example.com")

        with Session(engine) as db:
            unit = OrganizationUnit(name="Rama existente", unit_type=UnitType.BRANCH, country_code="AR")
            db.add(unit)
            db.flush()
            unit_id = str(unit.id)
            db.commit()

        request_response = reviewer.post(
            "/api/v1/community/membership-requests",
            json={"unit_id": unit_id},
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
        )
        assert request_response.status_code == 201
        request_id = request_response.json()["id"]

        decision = reviewer.post(
            f"/api/v1/community/review/requests/{request_id}",
            json={"decision": "approved", "note": "Intento de autoaprobación."},
            headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
        )
        assert decision.status_code == 409

        with Session(engine) as db:
            record = db.get(UnitMembership, uuid.UUID(request_id))
            assert record is not None
            assert record.status.value == "pending"
            assert record.reviewer_account_id is None
            assert record.account_id == reviewer_id
    finally:
        cleanup(reviewer, unused_client, engine=engine)

@pytest.mark.parametrize("unit_type", ["branch", "stake"])
def test_creating_unit_joins_unaffiliated_reviewer_and_preserves_existing_membership(monkeypatch, unit_type):
    reviewer, unused_client, engine = build_clients()
    try:
        seed_account(engine, "reviewer@example.com")
        monkeypatch.setattr(settings, "community_reviewer_emails", "reviewer@example.com")
        headers = {"Origin": "http://localhost:5173", "X-CSRF-Token": login(reviewer, "reviewer@example.com")}
        with Session(engine) as db:
            unit = OrganizationUnit(name="Rama previa", unit_type=UnitType.BRANCH, country_code="AR")
            db.add(unit)
            db.flush()
            previous_id = str(unit.id)
            db.commit()
        pending = reviewer.post(
            "/api/v1/community/membership-requests", json={"unit_id": previous_id}, headers=headers
        )
        assert pending.status_code == 201

        creation = reviewer.post(
            "/api/v1/community/units", json={"name": "Mi unidad", "unit_type": unit_type, "country_code": "AR"},
            headers=headers,
        )
        assert creation.status_code == 201
        new_unit = creation.json()
        assert new_unit["joined"] is True
        memberships = reviewer.get("/api/v1/community/membership/me").json()
        assert {item["status"] for item in memberships} == {"approved", "pending"}
        approved = next(item for item in memberships if item["status"] == "approved")
        assert approved["unit"]["id"] == new_unit["id"]
        assert approved["provisional"] is True
        assert len(reviewer.get("/api/v1/community/review/requests").json()) == 1
        assert reviewer.post("/api/v1/social/posts", json={"body": "Ya puedo publicar"}, headers=headers).status_code == 201

        another = reviewer.post(
            "/api/v1/community/units", json={"name": "Otra unidad", "unit_type": "branch", "country_code": "AR"},
            headers=headers,
        )
        assert another.status_code == 201
        assert another.json()["joined"] is True
        current = reviewer.get("/api/v1/community/membership/me").json()
        assert {item["unit"]["id"] for item in current if item["status"] == "approved"} == {
            new_unit["id"], another.json()["id"]
        }
    finally:
        cleanup(reviewer, unused_client, engine=engine)


def test_independent_requests_and_approvals_for_two_communities(monkeypatch):
    member, reviewer, engine = build_clients()
    try:
        seed_account(engine, "member@example.com")
        seed_account(engine, "reviewer@example.com")
        monkeypatch.setattr(settings, "community_reviewer_emails", "reviewer@example.com")
        origin = {"Origin": "http://localhost:5173"}
        member_headers = {**origin, "X-CSRF-Token": login(member, "member@example.com")}
        reviewer_headers = {**origin, "X-CSRF-Token": login(reviewer, "reviewer@example.com")}
        community_path = "/api/v1/community"
        unit_ids = []
        request_ids = []
        for name in ("Rama Primera", "Rama Segunda"):
            response = reviewer.post(
                f"{community_path}/units", json={"name": name, "unit_type": "branch", "country_code": "AR"},
                headers=reviewer_headers,
            )
            assert response.status_code == 201
            unit_id = response.json()["id"]
            unit_ids.append(unit_id)
            path = f"{community_path}/membership-requests"
            request = member.post(path, json={"unit_id": unit_id}, headers=member_headers)
            assert request.status_code == 201
            request_ids.append(request.json()["id"])
            assert member.post(path, json={"unit_id": unit_id}, headers=member_headers).status_code == 409
        for request_id in request_ids:
            response = reviewer.post(
                f"{community_path}/review/requests/{request_id}", json={"decision": "approved"},
                headers=reviewer_headers,
            )
            assert response.status_code == 200
        available = member.get(f"{community_path}/units/me").json()
        assert {item["id"] for item in available} == set(unit_ids)
        for unit_id in unit_ids:
            response = member.post(
                "/api/v1/social/posts", json={"body": "Publicación", "unit_id": unit_id}, headers=member_headers
            )
            assert response.status_code == 201
        assert member.get("/api/v1/profile/me").status_code == 200
    finally:
        cleanup(member, reviewer, engine=engine)


def test_unit_name_is_unique_by_type_after_normalization(monkeypatch):
    reviewer, unused, engine = build_clients()
    try:
        seed_account(engine, "reviewer@example.com")
        monkeypatch.setattr(settings, "community_reviewer_emails", "reviewer@example.com")
        headers = {"Origin": "http://localhost:5173", "X-CSRF-Token": login(reviewer, "reviewer@example.com")}
        path = "/api/v1/community/units"
        initial = {"name": "Estaca Varela", "unit_type": "stake", "country_code": "AR"}
        assert reviewer.post(path, json=initial, headers=headers).status_code == 201
        repeated = {**initial, "name": "  ESTACA   VARELA  ", "country_code": "UY"}
        assert reviewer.post(path, json=repeated, headers=headers).status_code == 409
        assert len(reviewer.get(path).json()) == 1
    finally:
        cleanup(reviewer, unused, engine=engine)


def test_events_inherit_through_active_units_with_one_private_response(monkeypatch):
    member, reviewer, engine = build_clients()
    member_email, reviewer_email = "eventmember@example.com", "eventreviewer@example.com"
    try:
        member_id = seed_account(engine, member_email)
        reviewer_id = seed_account(engine, reviewer_email)
        monkeypatch.setattr(settings, "community_reviewer_emails", reviewer_email)
        with Session(engine) as db:
            stake = OrganizationUnit(id=uuid.uuid4(), name="Estaca Varela", unit_type=UnitType.STAKE, country_code="AR")
            ward = OrganizationUnit(id=uuid.uuid4(), name="Barrio Centro", unit_type=UnitType.WARD, country_code="AR", parent_id=stake.id)
            branch = OrganizationUnit(id=uuid.uuid4(), name="Rama Zeballos", unit_type=UnitType.BRANCH, country_code="AR", parent_id=ward.id)
            other = OrganizationUnit(id=uuid.uuid4(), name="Otra estaca", unit_type=UnitType.STAKE, country_code="AR")
            for unit in (stake, ward, branch, other):
                db.add(unit)
                db.flush()
            db.add_all([
                UnitMembership(account_id=member_id, unit_id=branch.id, status=MembershipStatus.APPROVED),
                UnitMembership(account_id=member_id, unit_id=stake.id, status=MembershipStatus.APPROVED),
                UnitMembership(account_id=reviewer_id, unit_id=branch.id, status=MembershipStatus.APPROVED),
                UnitMembership(account_id=member_id, unit_id=other.id, status=MembershipStatus.PENDING),
            ])
            stake_id, ward_id, branch_id, other_id = stake.id, ward.id, branch.id, other.id
            db.commit()

        stake_url = f"/api/v1/community/units/{stake_id}/events"
        branch_url = f"/api/v1/community/units/{branch_id}/events"
        other_url = f"/api/v1/community/units/{other_id}/events"
        reminders = "/api/v1/community/events/reminders"
        assert member.get(stake_url).status_code == 401
        origin = {"Origin": "http://localhost:5173"}
        member_headers = {**origin, "X-CSRF-Token": login(member, member_email)}
        reviewer_headers = {**origin, "X-CSRF-Token": login(reviewer, reviewer_email)}
        upcoming = datetime.now(timezone.utc) + timedelta(hours=2)
        payload = {"title": "Conferencia", "event_type": "Conferencia", "starts_at": upcoming.isoformat(),
                   "presiding_authority": "Presidencia de estaca"}
        assert member.post(stake_url, json=payload, headers=member_headers).status_code == 403
        assert reviewer.post(stake_url, json=payload, headers=origin).status_code == 403
        assert reviewer.post(other_url, json=payload, headers=reviewer_headers).status_code == 404
        assert reviewer.post(stake_url, json={**payload, "starts_at": "2000-01-01T08:00:00Z"},
                             headers=reviewer_headers).status_code == 422
        assert reviewer.post(stake_url, json={**payload, "starts_at": "2100-01-01T08:00:00"},
                             headers=reviewer_headers).status_code == 422
        created = reviewer.post(stake_url, json=payload, headers=reviewer_headers)
        assert created.status_code == 201, created.text
        event = created.json()
        assert datetime.fromisoformat(event["starts_at"]) == upcoming
        assert event["unit_name"] == "Estaca Varela"
        assert member.get(branch_url).json() == [event]
        assert member.get(other_url).status_code == 404
        assert member.get(reminders).json() == []
        assert member.get(reminders).headers["cache-control"] == "no-store"
        response_url = f"/api/v1/community/events/{event['id']}/response"
        assert member.put(response_url, json={"attendance": None, "reminder_enabled": True},
                          headers=member_headers).status_code == 200
        assert len(member.get(reminders).json()) == 1
        assert reviewer.get(reminders).json() == []
        assert member.put(response_url, json={"attendance": "accepted", "reminder_enabled": True},
                          headers=member_headers).status_code == 200
        assert member.get(branch_url).json()[0]["attendance"] == "accepted"
        assert member.get(stake_url).json()[0]["attendance"] == "accepted"
        assert reviewer.get(stake_url).json()[0]["attendance"] is None
        assert member.put(response_url, json={"attendance": "declined", "reminder_enabled": False},
                          headers=member_headers).status_code == 200
        assert member.get(reminders).json() == []
        assert member.get(branch_url).json()[0]["attendance"] == "declined"

        local = reviewer.post(branch_url, json={**payload, "title": "Actividad local"}, headers=reviewer_headers)
        assert local.status_code == 201
        assert len(member.get(branch_url).json()) == 2
        assert len(member.get(stake_url).json()) == 1

        distant = reviewer.post(stake_url, json={
            **payload, "starts_at": (upcoming + timedelta(days=2)).isoformat(),
        }, headers=reviewer_headers)
        assert distant.status_code == 201
        distant_url = f"/api/v1/community/events/{distant.json()['id']}/response"
        assert member.put(distant_url, json={"attendance": None, "reminder_enabled": True},
                          headers=member_headers).status_code == 200
        assert member.get(reminders).json() == []

        with Session(engine) as db:
            db.execute(update(OrganizationUnit).where(OrganizationUnit.id == ward_id).values(status=UnitStatus.INACTIVE))
            db.commit()
        assert [item["title"] for item in member.get(branch_url).json()] == ["Actividad local"]
        assert reviewer.get(stake_url).status_code == 404
        assert reviewer.put(response_url, json={"attendance": "accepted", "reminder_enabled": True},
                            headers=reviewer_headers).status_code == 404

        assert member.put(response_url, json={"attendance": "accepted", "reminder_enabled": True},
                          headers=member_headers).status_code == 200
        with Session(engine) as db:
            link = db.scalar(select(UnitMembership).where(UnitMembership.account_id == member_id, UnitMembership.unit_id == stake_id))
            link.status = MembershipStatus.REVOKED
            db.commit()
        assert member.get(reminders).json() == []
    finally:
        cleanup(member, reviewer, engine=engine)
