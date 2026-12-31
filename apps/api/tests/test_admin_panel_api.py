from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
from PIL import Image

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.community import CommunitySector, MembershipStatus, OrganizationUnit, UnitMembership, UnitType
from app.models.identity import Account
from app.models.profile import UserProfile
from tests import test_spiritual_api
from tests.test_spiritual_api import headers

accounts = test_spiritual_api.accounts

PREFIX = "/api/v1/admin"
CSRF_ORIGIN = {"Origin": "http://localhost:5173"}
PASSWORD = "a-long-test-password"


def elevate(client, auth):
    response = client.post(f"{PREFIX}/session", json={"password": PASSWORD}, headers=auth)
    assert response.status_code == 204, response.text


def grant(client, auth, account, role):
    return client.put(f"{PREFIX}/roles/{account}", json={"role": role, "reason": "Asignación de prueba"}, headers=auth)


def action(client, auth, path, operation, reason="Motivo operativo", **fields):
    return client.post(f"{PREFIX}/{path}/actions", json={"action": operation, "reason": reason, **fields}, headers=auth)


def test_permissions_step_up_revocation_and_private_accounts(accounts, monkeypatch):
    (owner, support, member), emails, ids, engine = accounts
    assert owner.get(f"{PREFIX}/overview").status_code == 401
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    owner_auth, support_auth, member_auth = [headers(client, email) for client, email in zip((owner, support, member), emails)]
    with Session(engine) as db:
        db.add(UserProfile(account_id=ids[2], display_name="Caso de prueba", username="pruebapanel"))
        db.commit()
    assert owner.get(f"{PREFIX}/access").json()["role"] == "superadministrator"
    assert member.get(f"{PREFIX}/access").json()["role"] is None
    assert member.get(f"{PREFIX}/accounts/{ids[2]}").status_code == 403
    assert member.post(f"{PREFIX}/search", json={"q": emails[2]}, headers=member_auth).status_code == 403
    assert grant(owner, owner_auth, ids[1], "support").status_code == 403
    assert owner.post(f"{PREFIX}/session", json={"password": PASSWORD}, headers=CSRF_ORIGIN).status_code == 403
    sent = "never-echo-this-password"
    bad = owner.post(f"{PREFIX}/session", json={"password": sent}, headers=owner_auth)
    assert bad.status_code == 403 and sent not in bad.text
    elevate(owner, owner_auth)
    assert grant(owner, owner_auth, ids[0], None).status_code == 403
    assert grant(owner, owner_auth, ids[1], "superadministrator").status_code == 422
    assert grant(owner, owner_auth, ids[1], "support").status_code == 204
    assert grant(support, support_auth, ids[1], "administrator").status_code == 403

    response = support.post(f"{PREFIX}/accounts/search", json={"q": "pruebapanel", "verified": True}, headers=support_auth)
    assert response.status_code == 200, response.text
    entry, = response.json()["items"]
    assert response.headers["cache-control"] == "no-store" and "Cookie" in response.headers["vary"]
    assert entry["id"] == str(ids[2]) and entry["email"] is None and entry["email_verified"]
    assert "birth_date" not in entry and "history" not in support.get(f"{PREFIX}/accounts/{ids[2]}").json()
    found = support.post(f"{PREFIX}/search", json={"q": emails[2]}, headers=support_auth).json()
    assert found == {"accounts": []}
    assert owner.post(f"{PREFIX}/search", json={"q": emails[2]}, headers=owner_auth).json()["accounts"][0]["email"] == emails[2]
    assert support.get(f"{PREFIX}/audit").status_code == 403

    assert grant(owner, owner_auth, ids[1], "analyst").status_code == 204
    overview = support.get(f"{PREFIX}/overview?days=7")
    assert overview.status_code == 200, overview.text
    assert len(overview.json()["series"]) == 7 and overview.json()["recent"] == []
    assert overview.json()["metrics"]["accounts"] == 3
    assert support.get(f"{PREFIX}/overview?start=2020-01-01&end=2026-01-01").status_code == 422
    assert support.get(f"{PREFIX}/accounts/{ids[2]}").status_code == 403
    assert grant(owner, owner_auth, ids[1], None).status_code == 204
    assert support.get(f"{PREFIX}/overview").status_code == 403
    assert owner.delete(f"{PREFIX}/session", headers=owner_auth).status_code == 204
    assert owner.get(f"{PREFIX}/access").json()["write_ready"] is False
    assert grant(owner, owner_auth, ids[1], "support").status_code == 403
    assert set(row["action"] for row in owner.get(f"{PREFIX}/audit").json()["items"]) >= {
        "role_changed", "panel_enter", "panel_exit", "panel_reauthentication",
    }
    assert owner.delete(f"{PREFIX}/audit", headers=owner_auth).status_code == 405


def test_sanctions_are_audited_and_apply_to_the_social_entry_points(accounts, monkeypatch):
    (owner, moderator, member), emails, ids, engine = accounts
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    owner_auth, moderator_auth, member_auth = [headers(client, email) for client, email in zip((owner, moderator, member), emails)]
    elevate(owner, owner_auth)
    assert grant(owner, owner_auth, ids[1], "moderator").status_code == 204
    elevate(moderator, moderator_auth)
    path = f"accounts/{ids[2]}"
    assert action(moderator, moderator_auth, path, "delete").status_code == 403
    assert action(moderator, moderator_auth, f"accounts/{ids[0]}", "warn").status_code == 403
    assert action(moderator, moderator_auth, path, "warn", "Respetá las normas de la comunidad.").status_code == 204
    warning, = member.get("/api/v1/notifications/warnings").json()
    assert set(warning) == {"id", "message", "created_at"}
    assert warning["message"] == "Respetá las normas de la comunidad."
    assert moderator.get("/api/v1/notifications/warnings").json() == []

    posts = "/api/v1/social/posts"
    assert action(moderator, moderator_auth, path, "restrict_posting").status_code == 204
    assert member.post(posts, json={"audience": "members", "body": "Texto"}, headers=member_auth).status_code == 403
    assert action(moderator, moderator_auth, path, "restore_posting").status_code == 204
    # The supported personal audience is used by Inicio.
    assert member.post(posts, json={"audience": "members", "body": "Texto"}, headers=member_auth).status_code == 201

    until = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    assert action(moderator, moderator_auth, path, "suspend", until=until).status_code == 204
    assert member.get("/api/v1/auth/me").status_code == 401
    with Session(engine) as db:
        db.get(Account, ids[2]).suspended_until = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    member_auth = headers(member, emails[2])
    status = owner.get(f"{PREFIX}/{path}").json()
    assert status["account"]["status"] == "active"
    assert any(event["action"] == "suspension_expired" for event in status["history"])
    assert action(owner, owner_auth, path, "disable").status_code == 204
    assert action(owner, owner_auth, path, "reactivate").status_code == 204


def test_verification_never_grants_platform_permissions_or_exposes_study_entries(accounts, monkeypatch):
    (owner, verifier, member), emails, ids, engine = accounts
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    owner_auth, verifier_auth, member_auth = [headers(client, email) for client, email in zip((owner, verifier, member), emails)]
    elevate(owner, owner_auth)
    assert grant(owner, owner_auth, ids[1], "verifier").status_code == 204
    elevate(verifier, verifier_auth)
    with Session(engine) as db:
        unit = OrganizationUnit(name="Rama de prueba", unit_type=UnitType.BRANCH, country_code="AR")
        db.add(unit)
        db.flush()
        unit_id = str(unit.id)
        db.commit()
    member_request = member.post("/api/v1/community/membership-requests", json={"unit_id": unit_id}, headers=member_auth).json()
    path = f"verifications/{member_request['id']}"
    assert action(verifier, verifier_auth, path, "needs_info", "Confirmá solo la unidad que elegiste.").status_code == 204
    snapshot = member.get("/api/v1/community/membership/me").json()[0]
    assert snapshot["status"] == "pending" and snapshot["review_stage"] == "needs_info"
    assert "unidad" in snapshot["follow_up"]
    assert verifier.get(f"{PREFIX}/verifications?status=needs_info").json()["items"][0]["id"] == member_request["id"]
    reply_path = f"/api/v1/community/membership-requests/{member_request['id']}/reply"
    assert verifier.post(reply_path, json={"message": "Intento ajeno"}, headers=verifier_auth).status_code == 404
    assert member.post(reply_path, json={"message": "Confirmo la rama elegida."}, headers=member_auth).status_code == 204
    assert verifier.get(f"{PREFIX}/{path}").json()["reply"] == "Confirmo la rama elegida."
    assert verifier.get(f"{PREFIX}/alerts").json() == [{"kind": "verification_reply", "count": 1}]
    assert action(verifier, verifier_auth, path, "approve").status_code == 204
    assert verifier.get(f"{PREFIX}/{path}").json()["verification"]["state"] == "approved"
    assert member.get(f"{PREFIX}/{path}").status_code == 403
    assert member.get(f"{PREFIX}/access").json()["role"] is None
    assert verifier.get(f"{PREFIX}/accounts/{ids[2]}").status_code == 403
    written = member.post("/api/v1/spiritual/study/entries",
                          json={"kind": "journal", "body": "Reflexión privada"}, headers=member_auth)
    private_id = written.json()["id"]
    assert owner.get(f"/api/v1/spiritual/study/entries/{private_id}").status_code == 404
    assert "Reflexión privada" not in owner.post(f"{PREFIX}/search", json={"q": "Reflexión"}, headers=owner_auth).text


def test_sensitive_reports_media_scope_and_operational_alerts(accounts, monkeypatch):
    (owner, moderator, member), emails, ids, engine = accounts
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    owner_auth, moderator_auth, member_auth = [headers(client, email) for client, email in zip((owner, moderator, member), emails)]
    elevate(owner, owner_auth)
    assert grant(owner, owner_auth, ids[1], "moderator").status_code == 204
    elevate(moderator, moderator_auth)
    response = owner.post("/api/v1/social/posts", json={"audience": "members", "body": "Publicación visible"}, headers=owner_auth)
    assert response.status_code == 201, response.text
    post_id = response.json()["id"]
    report_url = "/api/v1/moderation/reports"
    report = {"target_kind": "post", "target_id": post_id, "reason": "minor_safety", "note": "Caso sensible"}
    assert member.post(report_url, json=report, headers=member_auth).status_code == 204
    sensitive, = owner.get(f"{PREFIX}/reports").json()["items"]
    assert sensitive["priority"] == "sensitive"
    assert moderator.get(f"{PREFIX}/reports").json()["items"] == []
    path = f"reports/{sensitive['id']}"
    assert moderator.get(f"{PREFIX}/{path}").status_code == 404
    assert moderator.get(f"{PREFIX}/{path}/media/{post_id}").status_code == 404
    assert action(moderator, moderator_auth, path, "dismiss").status_code == 404
    assert action(owner, owner_auth, path, "assign", assignee_id=str(ids[1])).status_code == 422
    assert owner.get(f"{PREFIX}/alerts").json() == [{"kind": "report_priority", "count": 1}]
    assert moderator.get(f"{PREFIX}/alerts").json() == []
    assert owner.get(f"{PREFIX}/{path}").json()["body"] == "Publicación visible"
    assert action(owner, owner_auth, path, "hide").status_code == 204
    assert member.get(f"/api/v1/social/posts/{post_id}").status_code == 404
    assert owner.get(f"{PREFIX}/reports?status=resolved").json()["items"][0]["id"] == sensitive["id"]


def test_existing_visibility_governs_reporting_profiles_and_sectors(accounts, monkeypatch):
    (owner, _, member), emails, ids, engine = accounts
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    owner_auth, member_auth = headers(owner, emails[0]), headers(member, emails[2])
    with Session(engine) as db:
        unit = OrganizationUnit(name="Rama de prueba", unit_type=UnitType.BRANCH, country_code="AR")
        db.add(unit)
        db.flush()
        sector = CommunitySector(unit_id=unit.id, name="Grupo de prueba", name_key="grupo de prueba", description="")
        db.add(sector)
        db.flush()
        sector_id, unit_id = str(sector.id), unit.id
        db.commit()
    target = {"target_kind": "sector", "target_id": sector_id, "reason": "harassment"}
    assert member.post("/api/v1/moderation/reports", json=target, headers=member_auth).status_code == 404
    with Session(engine) as db:
        db.add(UnitMembership(account_id=ids[2], unit_id=unit_id, status=MembershipStatus.APPROVED))
        db.commit()
    assert member.post("/api/v1/moderation/reports", json=target, headers=member_auth).status_code == 204
    assert member.post("/api/v1/moderation/reports", json=target, headers=member_auth).status_code == 204
    report, = owner.get(f"{PREFIX}/reports").json()["items"]
    assert report["target_kind"] == "sector"
    assert owner.get(f"{PREFIX}/reports/{report['id']}").json()["body"] == "Grupo de prueba"
    assert owner.post(f"{PREFIX}/search", json={"q": "grupo"}, headers=owner_auth).json()["groups"][0]["id"] == sector_id
    assert member.post(f"/api/v1/profile/report/person/{ids[0]}", json={"reason": "spam"}, headers=member_auth).status_code == 404


def test_content_editor_changes_only_the_shared_daily_schedule(accounts, monkeypatch):
    (owner, editor, member), emails, ids, _ = accounts
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    owner_auth, editor_auth, member_auth = [headers(client, email) for client, email in zip((owner, editor, member), emails)]
    elevate(owner, owner_auth)
    assert grant(owner, owner_auth, ids[1], "editor").status_code == 204
    today = member.get("/api/v1/spiritual/daily").json()["day"]
    path = f"{PREFIX}/daily/{today}"
    payload = {"reference_id": 2, "reason": "Tema semanal del piloto"}
    assert editor.put(path, json=payload, headers=editor_auth).status_code == 403
    assert member.put(path, json=payload, headers=member_auth).status_code == 403
    elevate(editor, editor_auth)
    assert editor.put(path, json={**payload, "reference_id": 9999}, headers=editor_auth).status_code == 404
    assert editor.put(path, json=payload, headers=editor_auth).status_code == 204
    assert member.get("/api/v1/spiritual/daily").json()["scripture"]["id"] == 2
    assert editor.get(f"{PREFIX}/accounts/{ids[2]}").status_code == 403
    assert editor.get(f"{PREFIX}/reports").status_code == 403
    assert any(event["action"] == "daily_scheduled" for event in owner.get(f"{PREFIX}/audit").json()["items"])


def test_image_and_profile_reports_are_limited_to_the_reported_resource(accounts, monkeypatch, tmp_path):
    (owner, _, member), emails, _, _ = accounts
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    owner_auth, member_auth = headers(owner, emails[0]), headers(member, emails[2])
    posts = "/api/v1/social/posts"
    post = member.post(posts, json={"audience": "members", "body": "Publicación con dos fotos"}, headers=member_auth).json()
    buffer = BytesIO()
    Image.new("RGB", (4, 4)).save(buffer, format="PNG")
    images = []
    for _ in range(2):
        uploaded = member.post(f"{posts}/{post['id']}/media", files={"file": ("foto.png", buffer.getvalue(), "image/png")},
                               headers=member_auth)
        assert uploaded.status_code == 201
        images.append(uploaded.json()["id"])
    assert owner.post("/api/v1/moderation/reports", json={"target_kind": "image", "target_id": images[0], "reason": "spam"},
                      headers=owner_auth).status_code == 204
    assert owner.post(f"/api/v1/profile/report/post/{post['id']}", json={"reason": "impersonation"}, headers=owner_auth).status_code == 204
    rows = {item["target_kind"]: item for item in owner.get(f"{PREFIX}/reports").json()["items"]}
    url = f"{PREFIX}/reports/{rows['image']['id']}"
    assert owner.get(f"{url}/media/{images[0]}").headers["content-type"] == "image/webp"
    assert owner.get(f"{url}/media/{images[1]}").status_code == 404
    assert owner.get(f"{PREFIX}/reports/{rows['account']['id']}").json()["target_account_id"] is not None
    elevate(owner, owner_auth)
    assert action(owner, owner_auth, f"reports/{rows['image']['id']}", "hide").status_code == 204
    assert member.get(f"{posts}/{post['id']}").status_code == 404


@pytest.mark.parametrize("previous_reason", ["spam", "minor_safety"])
def test_new_minor_safety_report_opens_a_case_after_prior_resolution(accounts, monkeypatch, previous_reason):
    (owner, moderator, member), emails, ids, _ = accounts
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    owner_auth, member_auth = headers(owner, emails[0]), headers(member, emails[2])
    elevate(owner, owner_auth)
    assert grant(owner, owner_auth, ids[1], "moderator").status_code == 204
    headers(moderator, emails[1])
    response = owner.post("/api/v1/social/posts", json={"audience": "members", "body": "Publicación visible"}, headers=owner_auth)
    assert response.status_code == 201
    target = {"target_kind": "post", "target_id": response.json()["id"]}
    url = "/api/v1/moderation/reports"
    assert member.post(url, json={**target, "reason": previous_reason}, headers=member_auth).status_code == 204
    previous, = owner.get(f"{PREFIX}/reports").json()["items"]
    path = f"reports/{previous['id']}"
    assert action(owner, owner_auth, path, "dismiss", "Se cerró el caso anterior.").status_code == 204

    assert member.post(url, json={**target, "reason": "spam"}, headers=member_auth).status_code == 204
    assert owner.get(f"{PREFIX}/reports?status=pending").json()["items"] == []
    for _ in range(2):
        assert member.post(url, json={**target, "reason": "minor_safety", "note": "Nuevo aviso"}, headers=member_auth).status_code == 204

    new_case, = owner.get(f"{PREFIX}/reports?status=pending").json()["items"]
    assert new_case["id"] != previous["id"]
    assert new_case["reason"] == "minor_safety" and new_case["priority"] == "sensitive"
    assert owner.get(f"{PREFIX}/reports/{new_case['id']}").json()["note"] == "Nuevo aviso"
    assert owner.get(f"{PREFIX}/alerts").json() == [{"kind": "report_priority", "count": 1}]
    assert moderator.get(f"{PREFIX}/reports/{new_case['id']}").status_code == 404
    closed = owner.get(f"{PREFIX}/{path}").json()
    assert closed["report"]["state"] == "dismissed"
    assert closed["resolution"] == "Se cerró el caso anterior."


@pytest.mark.parametrize("operator_blocks", [True, False])
def test_admin_post_search_obeys_home_visibility_in_both_block_directions(accounts, monkeypatch, operator_blocks):
    (owner, visible_author, blocked_author), emails, _, _ = accounts
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    auth = {client: headers(client, email) for client, email in zip((owner, visible_author, blocked_author), emails)}

    def publish(client):
        response = client.post("/api/v1/social/posts", json={"audience": "members", "body": "Texto para buscar"}, headers=auth[client])
        assert response.status_code == 201
        return response.json()["id"]

    owner_post, visible_post, blocked_post = map(publish, (owner, visible_author, blocked_author))
    initial = owner.post(f"{PREFIX}/search", json={"q": "Texto para buscar"}, headers=auth[owner])
    assert {post["id"] for post in initial.json()["posts"]} == {owner_post, visible_post, blocked_post}
    blocker, target_id = (owner, blocked_post) if operator_blocks else (blocked_author, owner_post)
    assert blocker.post("/api/v1/safety/blocks", json={"target_kind": "post", "target_id": target_id},
                        headers=auth[blocker]).status_code == 204

    assert owner.get(f"/api/v1/social/posts/{blocked_post}").status_code == 404
    visible = owner.post(f"{PREFIX}/search", json={"q": "Texto para buscar"}, headers=auth[owner])
    assert visible.status_code == 200
    assert {post["id"] for post in visible.json()["posts"]} == {owner_post, visible_post}
