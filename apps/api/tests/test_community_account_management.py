from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.main import app
from app.media.account_cleanup import purge_account_media
from app.media.storage import LocalMediaStorage, MediaStorageError, get_media_storage
from app.models.account_block import AccountBlock
from app.models.account_management import AccountAdministrationAction, AccountMediaDeletion
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitType
from app.models.identity import Account, UserSession
from app.models.profile import UserProfile
from app.models.profile_avatar import ProfileAvatar
from tests.test_spiritual_api import accounts, headers

management_accounts = accounts
AUTH = "/api/v1/auth"
COMMUNITY = "/api/v1/community"
SOCIAL = "/api/v1/social"


def test_self_removal_requires_password_and_revokes_account(management_accounts, tmp_path):
    (owner, peer, _), emails, ids, engine = management_accounts
    auth = headers(owner, emails[0])
    headers(peer, emails[1])
    storage = LocalMediaStorage(str(tmp_path))
    original_delete = storage.delete
    storage.delete = lambda key: (_ for _ in ()).throw(MediaStorageError("Synthetic storage failure"))
    app.dependency_overrides[get_media_storage] = lambda: storage
    key = f"{uuid4().hex}.webp"
    storage.put(key, b"image", "image/webp")
    with Session(engine) as db:
        if engine.dialect.name == "sqlite":
            db.connection().exec_driver_sql("PRAGMA foreign_keys=ON")
        db.add(ProfileAvatar(account_id=ids[0], storage_key=key, byte_size=5, width=1, height=1))
        db.commit()

    with TestClient(app) as second:
        headers(second, emails[0])
        remove = f"{AUTH}/me"
        password = {"current_password": "a-long-test-password"}
        assert owner.request("DELETE", remove, json=password).status_code == 403
        assert owner.request("DELETE", remove, json={"current_password": "incorrect"}, headers=auth).status_code == 400
        response = owner.request("DELETE", remove, json=password, headers=auth)
        assert response.status_code == 204, response.text
        assert settings.session_cookie_name in response.headers["set-cookie"]
        assert second.get(f"{AUTH}/me").status_code == 401
        assert peer.get(f"{AUTH}/me").status_code == 200

    with Session(engine) as db:
        assert db.get(Account, ids[0]) is None
        assert db.scalar(select(ProfileAvatar).where(ProfileAvatar.account_id == ids[0])) is None
        assert db.get(AccountMediaDeletion, key) is not None
        storage.delete = original_delete
        assert purge_account_media(db, storage) == 1
        db.commit()
    assert not (tmp_path / key).exists()


def test_global_account_admin_suspends_reactivates_and_removes(management_accounts, monkeypatch):
    (admin, target, member), emails, ids, engine = management_accounts
    admin_auth = headers(admin, emails[0])
    headers(target, emails[1])
    member_auth = headers(member, emails[2])
    monkeypatch.setattr(settings, "account_admin_emails", emails[0])
    monkeypatch.setattr(settings, "community_reviewer_emails", emails[2])
    routes = f"{AUTH}/admin/accounts"
    action = f"{routes}/{ids[1]}/actions"
    assert member.get(f"{AUTH}/admin/access").json() == {"can_manage_accounts": False, "can_manage_invites": False}
    assert member.get(routes).status_code == 403
    assert member.post(action, json={"action": "suspend"}, headers=member_auth).status_code == 403
    assert "cookie" in {field.strip().lower() for field in admin.get(routes).headers["vary"].split(",")}
    assert admin.get(routes, params={"q": emails[1]}).json()[0]["id"] == str(ids[1])
    assert admin.post(action, json={"action": "suspend"}).status_code == 403
    assert admin.post(f"{routes}/{ids[0]}/actions", json={"action": "delete"}, headers=admin_auth).status_code == 403
    for _ in range(2):
        assert admin.post(action, json={"action": "suspend"}, headers=admin_auth).status_code == 204
    assert target.get(f"{AUTH}/me").status_code == 401
    assert target.post(f"{AUTH}/login", json={"email": emails[1], "password": "a-long-test-password"},
                       headers={"Origin": "http://localhost:5173"}).status_code == 401
    assert admin.post(action, json={"action": "reactivate"}, headers=admin_auth).status_code == 204
    assert target.get(f"{AUTH}/me").status_code == 401
    headers(target, emails[1])
    assert admin.post(action, json={"action": "delete"}, headers=admin_auth).status_code == 204
    assert target.get(f"{AUTH}/me").status_code == 401
    with Session(engine) as db:
        actions = db.scalars(select(AccountAdministrationAction).order_by(AccountAdministrationAction.created_at)).all()
        assert [entry.action for entry in actions] == ["suspend", "reactivate", "delete"]
        assert all(entry.actor_id == ids[0] and entry.target_id == ids[1] for entry in actions)
        assert db.get(Account, ids[1]) is None
        if engine.dialect.name == "postgresql":
            assert db.scalar(select(UserSession.id).where(UserSession.account_id == ids[1])) is None


def test_community_edit_directory_and_sector_visibility(management_accounts, monkeypatch):
    (reviewer, member, outsider), emails, ids, engine = management_accounts
    auth = headers(reviewer, emails[0])
    member_auth = headers(member, emails[1])
    outside_auth = headers(outsider, emails[2])
    monkeypatch.setattr(settings, "community_reviewer_emails", emails[0])
    with Session(engine) as db:
        stake = OrganizationUnit(name="Estaca", name_key="estaca", unit_type=UnitType.STAKE, country_code="AR")
        db.add(stake)
        db.flush()
        unit = OrganizationUnit(name="Rama", name_key="rama", unit_type=UnitType.BRANCH, country_code="AR", parent_id=stake.id)
        other_unit = OrganizationUnit(name="Otra", name_key="otra", unit_type=UnitType.BRANCH, country_code="AR")
        db.add_all([unit, other_unit])
        db.flush()
        unit_id, other_id, stake_id = str(unit.id), str(other_unit.id), str(stake.id)
        db.add_all([UnitMembership(account_id=account, unit_id=unit.id, status=MembershipStatus.APPROVED) for account in ids[:2]])
        db.add(UnitMembership(account_id=ids[2], unit_id=other_unit.id, status=MembershipStatus.APPROVED))
        db.add(UserProfile(account_id=ids[1], display_name="Perfil visible", username="perfil_visible", bio="Biografía privada"))
        db.commit()

    scope = f"{COMMUNITY}/units/{unit_id}"
    directory = outsider.get(f"{scope}/members")
    assert directory.status_code == 200
    assert directory.headers["cache-control"] == "no-store"
    assert {"display_name": "Perfil visible", "username": "perfil_visible"} in directory.json()
    assert emails[1] not in directory.text and "Biografía privada" not in directory.text
    assert len(outsider.get(f"{COMMUNITY}/units/{stake_id}/members").json()) == 2
    with TestClient(app) as anonymous:
        assert anonymous.get(f"{scope}/members").status_code == 401
    with Session(engine) as db:
        db.add(AccountBlock(owner_id=ids[1], blocked_id=ids[2]))
        db.commit()
    assert {"display_name": "Perfil visible", "username": "perfil_visible"} not in outsider.get(f"{scope}/members").json()

    assert member.put(scope, json={"name": "Cambio"}, headers=member_auth).status_code == 403
    assert reviewer.put(scope, json={"name": " OTRA "}, headers=auth).status_code == 409
    updated = reviewer.put(scope, json={"name": "  Rama  Sur  ", "administrative_area": "Buenos Aires",
                                       "locality": "Varela"}, headers=auth)
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Rama Sur"
    assert updated.json()["parent_id"] == stake_id

    endpoint = f"{scope}/sectors"
    assert member.post(endpoint, json={"name": "JAS"}, headers=member_auth).status_code == 403
    assert outsider.get(endpoint).status_code == 404
    assert reviewer.post(endpoint, json={"name": "Comunidad general"}, headers=auth).status_code == 422
    created = reviewer.post(endpoint, json={"name": "JAS", "description": "Actividades"}, headers=auth)
    assert created.status_code == 201, created.text
    sector = created.json()
    assert reviewer.post(endpoint, json={"name": "jas"}, headers=auth).status_code == 409
    assert member.get(endpoint).json() == [sector]

    form = {"body": "Publicación JAS", "unit_id": unit_id, "sector_id": sector["id"]}
    scoped_post = member.post(f"{SOCIAL}/posts", json=form, headers=member_auth)
    assert scoped_post.status_code == 201, scoped_post.text
    assert outsider.post(f"{SOCIAL}/posts", json={**form, "unit_id": other_id}, headers=outside_auth).status_code == 403
    ordinary = reviewer.post(f"{SOCIAL}/posts", json={"body": "General", "unit_id": unit_id}, headers=auth)
    assert ordinary.status_code == 201
    assert [post["id"] for post in reviewer.get(f"{SOCIAL}/feed?unit_id={unit_id}").json()["items"]] == [ordinary.json()["id"]]
    post_id = scoped_post.json()["id"]
    assert [post["id"] for post in reviewer.get(f"{SOCIAL}/feed?unit_id={unit_id}&sector_id={sector['id']}").json()["items"]] == [post_id]
    assert outsider.get(f"{SOCIAL}/posts/{post_id}").status_code == 404
    assert reviewer.post(f"{SOCIAL}/posts/{post_id}/comments", json={"body": "Comentario"}, headers=auth).status_code == 201

    event = {"title": "Actividad sectorial", "event_type": "Actividad", "presiding_authority": "Comunidad",
             "starts_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat()}
    assert member.post(f"{scope}/events", json=event, headers=member_auth).status_code == 403
    event["sector_id"] = sector["id"]
    assert outsider.post(f"{scope}/events", json=event, headers=outside_auth).status_code == 404
    added = member.post(f"{scope}/events", json=event, headers=member_auth)
    assert added.status_code == 201, added.text
    assert reviewer.get(f"{scope}/events").json() == []
    assert reviewer.get(f"{scope}/events?sector_id={sector['id']}").json() == [added.json()]
    response_path = f"{COMMUNITY}/events/{added.json()['id']}/response"
    assert reviewer.put(response_path, json={"attendance": "accepted", "reminder_enabled": True}, headers=auth).status_code == 200
    assert reviewer.get(f"{COMMUNITY}/events/reminders").json()[0]["sector_id"] == sector["id"]
