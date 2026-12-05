from datetime import UTC, date, datetime
from importlib import import_module
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.friendship import Friendship
from app.models.scripture import DailyScripture, ScriptureReference
from app.spiritual.service import reference_of_day
from tests.test_social_feed_api import build_clients, cleanup, login, seed_account

PREFIX = "/api/v1/spiritual"
POSTS = "/api/v1/social/posts"
FEED = "/api/v1/social/feed"


@pytest.fixture
def accounts():
    clients, engine = build_clients()
    emails = [f"spiritual-{index}@example.com" for index in range(3)]
    try:
        ids = [seed_account(engine, email) for email in emails]
        catalog = import_module("migrations.versions.0023_spiritual_ecosystem").CATALOG
        with Session(engine) as db:
            for key, work, book, path, chapter, first, last in catalog:
                db.add(ScriptureReference(id=key, work=work, book=book, path=path, chapter=chapter,
                                          verse_start=first, verse_end=last, source="gospel_library", language="spa"))
            low, high = sorted(ids[:2])
            db.add(Friendship(account_low=low, account_high=high, requester_id=ids[0], accepted_at=datetime.now(UTC)))
            db.commit()
        yield clients, emails, ids, engine
    finally:
        cleanup(clients, engine)


def headers(client, email):
    return {"Origin": "http://localhost:5173", "X-CSRF-Token": login(client, email)}


def test_daily_cutover_and_calendar_override(accounts):
    (owner, friend, guest), emails, _, engine = accounts
    assert guest.get(f"{PREFIX}/daily").status_code == 401
    headers(owner, emails[0])
    headers(friend, emails[1])
    today = owner.get(f"{PREFIX}/daily")
    assert today.status_code == 200
    assert today.headers["cache-control"] == "no-store"
    assert today.headers["vary"] == "Cookie"
    assert today.json() == friend.get(f"{PREFIX}/daily").json()
    assert today.json()["timezone"] == "America/Argentina/Buenos_Aires"
    assert today.json()["excerpt"]["edition"] == "Reina Valera 1909"
    assert today.json()["excerpt"]["text"].strip()

    with Session(engine) as db:
        before = datetime(2026, 12, 5, 2, 59, 59, tzinfo=UTC)
        midnight = datetime(2026, 12, 5, 3, 0, 0, tzinfo=UTC)
        day, previous = reference_of_day(db, before)
        next_day, following = reference_of_day(db, midnight)
        assert day == date(2026, 12, 4)
        assert next_day == date(2026, 12, 5)
        assert previous.id != following.id
        db.add(DailyScripture(day=next_day, reference_id=previous.id))
        db.flush()
        assert reference_of_day(db, midnight)[1].id == previous.id


def test_catalog_and_favorites(accounts):
    (owner, friend, _), emails, _, _ = accounts
    owner_headers = headers(owner, emails[0])
    headers(friend, emails[1])
    catalog = owner.get(f"{PREFIX}/references").json()
    assert len({item["work"] for item in catalog}) == 5
    assert all(item["language"] == "spa" and "text" not in item for item in catalog)
    psalm = catalog[0]
    assert psalm["official_url"] == "https://www.churchofjesuschrist.org/study/scriptures/ot/ps/23?lang=spa&id=p1-p4#p1"
    nephi = owner.get(f"{PREFIX}/references?work=book_of_mormon").json()[0]
    assert nephi["official_url"].endswith("/bofm/1-ne/3?lang=spa&id=p7#p7")
    assert owner.get(f"{PREFIX}/references?work=unknown").status_code == 422

    url = f"{PREFIX}/favorites/1"
    assert owner.put(url, headers={"Origin": "http://localhost:5173"}).status_code == 403
    assert owner.put(f"{PREFIX}/favorites/999999", headers=owner_headers).status_code == 404
    assert owner.put(f"{PREFIX}/favorites/9999999999", headers=owner_headers).status_code == 422
    assert owner.put(url, headers=owner_headers).status_code == 204
    assert owner.put(url, headers=owner_headers).status_code == 204
    assert owner.get(f"{PREFIX}/favorites").json() == [psalm]
    assert friend.get(f"{PREFIX}/favorites").json() == []
    assert owner.delete(url, headers=owner_headers).status_code == 204
    assert owner.delete(url, headers=owner_headers).status_code == 204
    assert owner.get(f"{PREFIX}/favorites").json() == []


def test_collections_are_private_and_support_crud(accounts):
    (owner, friend, _), emails, _, _ = accounts
    owner_headers = headers(owner, emails[0])
    other_headers = headers(friend, emails[1])
    endpoint = f"{PREFIX}/collections"
    assert owner.post(endpoint, json={"name": " "}, headers=owner_headers).status_code == 422
    created = owner.post(endpoint, json={"name": "  Fe  ", "description": "Apuntes"}, headers=owner_headers)
    assert created.status_code == 201
    data = created.json()
    assert data.keys() == {"id", "name", "description", "visibility"}
    assert data["name"] == "Fe"
    url = f"{endpoint}/{data['id']}"
    items = f"{url}/references"
    assert friend.get(endpoint).json() == []
    for method, path, payload in [
        ("GET", items, None), ("PUT", url, {"name": "Ingreso indebido"}),
        ("DELETE", url, None), ("PUT", f"{items}/1", None), ("DELETE", f"{items}/1", None),
    ]:
        assert friend.request(method, path, json=payload, headers=other_headers).status_code == 404
    assert owner.get(f"{endpoint}/{uuid4()}/references").status_code == 404
    edited = owner.put(url, json={"name": "Esperanza", "description": "Lecturas"}, headers=owner_headers)
    assert edited.json() == {"id": data["id"], "name": "Esperanza", "description": "Lecturas", "visibility": "private"}
    assert owner.put(f"{items}/999999", headers=owner_headers).status_code == 404
    assert owner.put(f"{items}/1", headers=owner_headers).status_code == 204
    assert owner.put(f"{items}/1", headers=owner_headers).status_code == 204
    assert [item["id"] for item in owner.get(items).json()] == [1]
    assert owner.delete(f"{items}/1", headers=owner_headers).status_code == 204
    assert owner.get(items).json() == []
    assert owner.put(f"{items}/1", headers=owner_headers).status_code == 204
    assert owner.delete(url, headers=owner_headers).status_code == 204
    assert owner.get(items).status_code == 404
    assert owner.get(endpoint).json() == []


def test_spiritual_post_uses_feed_interactions_visibility_and_review(accounts, monkeypatch):
    (owner, friend, guest), emails, ids, _ = accounts
    owner_headers, friend_headers, moderator_headers = [headers(client, email) for client, email in zip(
        (owner, friend, guest), emails, strict=True,
    )]
    monkeypatch.setattr(settings, "personal_moderator_accounts", {ids[2]})
    payload = {"audience": "friends", "scripture_id": 1}
    for changes in [{"scripture_id": 987}, {"scripture_id": "1"}, {"audience": "community"},
                    {"official_url": "https://example.com"}, {"body": "x" * 2001}]:
        assert owner.post(POSTS, json=payload | changes, headers=owner_headers).status_code == 422

    reference_only = owner.post(POSTS, json=payload, headers=owner_headers)
    assert reference_only.status_code == 201
    assert reference_only.json()["body"] == ""
    reflected = owner.post(POSTS, json=payload | {"body": "  Una reflexión personal.  "}, headers=owner_headers)
    assert reflected.status_code == 201
    post = reflected.json()
    assert post["scripture"]["id"] == 1
    assert post["body"] == "Una reflexión personal."
    ordinary = owner.post(POSTS, json={"body": "Normal", "audience": "friends"}, headers=owner_headers)
    assert ordinary.status_code == 201 and ordinary.json()["scripture"] is None

    ids_in_feed = {p["id"] for p in friend.get(f"{FEED}?friends_only=true").json()["items"]}
    assert {reference_only.json()["id"], post["id"], ordinary.json()["id"]} == ids_in_feed
    assert friend.get(f"{FEED}?mine_scriptures=true").json()["items"] == []
    filtered = owner.get(f"{FEED}?mine_scriptures=true&limit=1").json()
    assert filtered["items"][0]["scripture"] is not None
    assert filtered["next_before_id"] is not None
    assert guest.get(f"{POSTS}/{post['id']}").status_code == 404
    assert friend.get(f"{POSTS}/{post['id']}").json()["scripture"] == post["scripture"]
    assert friend.put(f"{POSTS}/{post['id']}/reaction", headers=friend_headers).status_code == 200
    assert friend.post(f"{POSTS}/{post['id']}/comments", json={"body": "Gracias."}, headers=friend_headers).status_code == 201
    assert friend.get(f"{POSTS}/{post['id']}").json()["comment_count"] == 1
    assert friend.post("/api/v1/moderation/reports", json={
        "target_kind": "post", "target_id": post["id"], "reason": "other",
    }, headers=friend_headers).status_code == 204
    reviewed = guest.get("/api/v1/moderation/queue").json()[0]
    assert reviewed["scripture"] == post["scripture"]
    assert guest.post(f"/api/v1/moderation/queue/{reviewed['id']}/resolve",
                      json={"decision": "hide", "note": "Prueba."}, headers=moderator_headers).status_code == 204
    assert owner.get(f"{POSTS}/{post['id']}").status_code == 404
    assert len(owner.get(f"{FEED}?mine_scriptures=true").json()["items"]) == 1


def test_public_collections_are_read_only_and_revert_to_private(accounts):
    (owner, friend, outsider), emails, _, _ = accounts
    owner_headers = headers(owner, emails[0])
    friend_headers = headers(friend, emails[1])
    public = f"{PREFIX}/public-collections"
    assert outsider.get(public).status_code == 401
    headers(outsider, emails[2])
    assert outsider.get(public).json() == []
    collections = f"{PREFIX}/collections"
    created = owner.post(collections, json={"name": "Referencias"}, headers=owner_headers).json()
    own_path = f"{collections}/{created['id']}"
    public_path = f"{public}/{created['id']}"
    assert friend.get(public_path).status_code == 404
    assert owner.put(f"{own_path}/references/1", headers=owner_headers).status_code == 204
    assert owner.put(own_path, json={"name": "Referencias", "visibility": "public"}, headers=owner_headers).status_code == 200
    assert owner.put(own_path, json={"name": "Referencias"}, headers=owner_headers).json()["visibility"] == "public"
    assert outsider.get(public).json()[0]["id"] == created["id"]
    read = outsider.get(public_path)
    assert read.headers["cache-control"] == "no-store"
    assert read.json()["references"][0]["id"] == 1
    assert "account_id" not in read.json()
    assert friend.get(f"{own_path}/references").status_code == 404
    assert friend.put(own_path, json={"name": "Cambio"}, headers=friend_headers).status_code == 404
    assert owner.put(own_path, json={"name": "Referencias", "visibility": "private"}, headers=owner_headers).status_code == 200
    assert outsider.get(public_path).status_code == 404
    assert outsider.get(public).json() == []


def test_presentation_is_private_until_owner_shares_with_friends(accounts):
    (owner, friend, outsider), emails, _, _ = accounts
    auth = headers(owner, emails[0])
    headers(friend, emails[1])
    headers(outsider, emails[2])
    base = "/api/v1/profile"
    presentation = {"member_activity": "inactive", "presentation_age": 31, "temple_recommend": False,
                    "marital_status": "widowed"}
    response = owner.patch(f"{base}/me", json={"presentation": presentation}, headers=auth)
    assert response.status_code == 200
    assert response.json()["presentation"] == {**presentation, "presentation_visibility": "private"}
    assert "birth_date" not in response.json()
    post = owner.post(POSTS, json={"audience": "friends", "body": "Perfil"}, headers=auth).json()
    link = f"{base}/from-content/post/{post['id']}"
    assert friend.get(link).json()["presentation"] is None
    shared = owner.patch(f"{base}/me", json={"presentation": {"presentation_visibility": "friends"}}, headers=auth)
    assert shared.json()["presentation"] == {**presentation, "presentation_visibility": "friends"}
    assert friend.get(link).json()["presentation"] == presentation
    assert outsider.get(link).status_code == 404
    assert owner.patch(f"{base}/me", json={"presentation": {"presentation_age": 9}}, headers=auth).status_code == 422
    assert owner.patch(f"{base}/me", json={"presentation": None}, headers=auth).status_code == 200
    assert friend.get(link).json()["presentation"] is None
