from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.main import app
from app.media.storage import get_media_storage
from app.models.comment import Comment
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership
from app.models.post import Post
from app.models.profile import UserProfile
from app.models.reaction import Reaction
from tests import test_account_blocks_api
from tests.test_account_blocks_api import SOCIAL, create_block, make_post
from tests.test_friends_community_feeds import FRIENDS, make_hierarchy
from tests.test_identity_registration_api import build_client as build_registration_client, teardown as teardown_registration
from tests.test_moderation_api import resolve
from tests.test_photo_posts_api import MemoryStorage, photo
from tests.test_social_feed_api import login, seed_account

community = test_account_blocks_api.community
HOME = f"{SOCIAL}/home-feed"


def personal(client, headers, body, audience="members"):
    response = client.post(f"{SOCIAL}/posts", json={"body": body, "audience": audience}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def become_friends(reader, reader_headers, author, author_headers, source):
    assert reader.post(FRIENDS, json={"kind": "post", "content_id": source}, headers=reader_headers).status_code == 204
    request, = author.get(FRIENDS).json()["items"]
    assert author.put(f'{FRIENDS}/{request["id"]}/accept', headers=author_headers).status_code == 204


def home_page(client, **params):
    response = client.get(HOME, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def ids_of(page):
    return [item["id"] for item in page["items"]]


def test_discovery_across_units_preserves_authorship_resources_and_blocks(community, monkeypatch):
    (reader, author, outsider), (reader_headers, author_headers, outsider_headers), engine, ids = community
    _, _, south = make_hierarchy(engine, ids)
    with Session(engine) as db:
        db.get(OrganizationUnit, UUID(south)).parent_id = None
        profile = UserProfile(account_id=ids[2], display_name="Otra rama", bio="Presentación personal",
                              presentation_age=24)
        db.add(profile)
        db.commit()
    unit_post = make_post(author, author_headers, "Solo mi comunidad")
    outside_unit_post = make_post(outsider, outsider_headers, "Solo la otra rama")
    private_post = personal(author, author_headers, "Privado", audience="friends")
    created = outsider.post(f"{SOCIAL}/posts/with-images", data={"audience": "members"},
                            files={"images": photo()}, headers=outsider_headers)
    assert created.status_code == 201, created.text
    photo_post = created.json()
    post_id = photo_post["id"]
    image_url = photo_post["images"][0]["url"]
    assert ids_of(home_page(reader)) == [post_id]
    assert reader.get(f"{SOCIAL}/posts/{post_id}").status_code == 200
    assert reader.get(image_url).status_code == 200
    assert reader.get(f"{SOCIAL}/posts/{private_post}").status_code == 404
    assert reader.get(f"{SOCIAL}/posts/{outside_unit_post}").status_code == 404
    assert ids_of(reader.get(f"{SOCIAL}/feed").json()) == [unit_post]
    assert ids_of(outsider.get(f"{SOCIAL}/feed", params={"unit_id": south}).json()) == [outside_unit_post]
    profile = reader.get(f"/api/v1/profile/from-content/post/{post_id}").json()
    assert profile["display_name"] == "Otra rama"
    assert profile["bio"] is None and profile["presentation"] is None

    with TestClient(app) as anonymous:
        assert anonymous.get(HOME).status_code == 401
        assert anonymous.get(image_url).status_code == 401
    assert reader.post(f"{SOCIAL}/posts/{post_id}/comments", json={"body": "Hola"}, headers=reader_headers).status_code == 201
    assert reader.put(f"{SOCIAL}/posts/{post_id}/reaction", headers=reader_headers).status_code == 200
    interaction = reader.get(f"{SOCIAL}/interactions", params={"post_ids": [post_id]}).json()[post_id]
    assert interaction == {"comment_count": 1, "reaction_count": 1, "is_reacted": True}
    assert reader.post("/api/v1/moderation/reports", headers=reader_headers,
                       json={"target_kind": "post", "target_id": post_id, "reason": "spam"}).status_code == 204
    assert create_block(reader, reader_headers, post_id).status_code == 204
    assert ids_of(home_page(reader)) == []
    assert reader.get(image_url).status_code == 404
    assert reader.get(f"{SOCIAL}/interactions", params={"post_ids": [post_id]}).json() == {}
    assert set(ids_of(home_page(author))) == {post_id, private_post}
    monkeypatch.setattr(settings, "personal_moderator_accounts", {ids[1]})
    report, = author.get("/api/v1/moderation/queue").json()
    assert resolve(author, author_headers, report["id"], "hide").status_code == 204
    assert ids_of(home_page(author)) == [private_post]
    assert outsider.get(image_url).status_code == 404
    new_post = personal(outsider, outsider_headers, "Publicación para miembros")
    assert new_post in ids_of(home_page(author))

    with Session(engine) as db:
        membership = db.scalar(select(UnitMembership).where(UnitMembership.account_id == ids[1]))
        membership.status = MembershipStatus.REVOKED
        db.commit()
    outside_page = home_page(author)
    assert outside_page["can_publish"] is True
    assert set(ids_of(outside_page)) == {private_post, new_post}
    assert author.get(f"{SOCIAL}/feed").status_code == 403
    after_revocation = personal(author, author_headers, "Inicio sigue disponible")
    assert after_revocation in ids_of(home_page(outsider))


def test_new_accounts_can_publish_and_interact_in_home_after_email_verification(monkeypatch):
    author, engine, sent = build_registration_client(monkeypatch)
    storage = MemoryStorage()
    app.dependency_overrides[get_media_storage] = lambda: storage
    origin = {"Origin": "http://localhost:5173"}
    try:
        with TestClient(app) as reader:
            credentials = {"birth_date": "1990-06-15", "password": "a-long-test-password"}
            accounts = ((author, "new-author@example.net", "Ana Pérez"), (reader, "new-reader@example.net", None))
            for client, email, display_name in accounts:
                registered = client.post("/api/v1/auth/register", json={
                    **credentials, "email": email, "username": email.split("@")[0].replace("-", "_"),
                    "display_name": display_name,
                }, headers=origin)
                assert registered.status_code == 202
                assert client.get(HOME).status_code == 401
                verified = client.post("/api/v1/auth/email-verification/verify",
                                       json={"token": sent[-1][1]}, headers=origin)
                assert verified.status_code == 200
            author_headers = {**origin, "X-CSRF-Token": login(author, "new-author@example.net")}
            reader_headers = {**origin, "X-CSRF-Token": login(reader, "new-reader@example.net")}
            assert author.get("/api/v1/community/units/me").json() == []
            assert reader.get("/api/v1/community/units/me").json() == []
            assert home_page(author)["can_publish"] and home_page(reader)["can_publish"]
            assert reader.get(f"{SOCIAL}/feed").status_code == 403
            search = reader.post("/api/v1/profile/people/search", json={"term": "@NEW_AUTHOR"}, headers=reader_headers)
            assert search.status_code == 200
            result, = search.json()["items"]
            assert result["username"] == "new_author"
            assert result["display_name"] == "Ana Pérez"
            assert "email" not in result
            for term in ("ana", "PEREZ", "ANA PÉREZ"):
                by_name = reader.post("/api/v1/profile/people/search", json={"term": term}, headers=reader_headers)
                assert by_name.json()["items"] == [result]

            text_post = personal(author, author_headers, "Mi primera publicación")
            photo_post = author.post(f"{SOCIAL}/posts/with-images", data={"audience": "members"},
                                     files={"images": photo()}, headers=author_headers)
            assert photo_post.status_code == 201, photo_post.text
            data = photo_post.json()
            assert data["body"] == ""
            assert set(ids_of(home_page(reader))) == {text_post, data["id"]}
            image_url = data["images"][0]["url"]
            assert reader.get(image_url).headers["content-type"] == "image/webp"

            path = f"{SOCIAL}/posts/{text_post}"
            assert reader.post(f"{path}/comments", json={"body": "Bienvenido"}, headers=reader_headers).status_code == 201
            assert reader.put(f"{path}/reaction", headers=reader_headers).status_code == 200
            counts = author.get(path).json()
            assert (counts["comment_count"], counts["reaction_count"]) == (1, 1)
            assert author.get("/api/v1/notifications").json()["items"][0]["post_id"] == text_post
            assert reader.post("/api/v1/moderation/reports", headers=reader_headers,
                               json={"target_kind": "post", "target_id": text_post, "reason": "spam"}).status_code == 204
            assert create_block(reader, reader_headers, text_post).status_code == 204
            assert ids_of(home_page(reader)) == []
            assert reader.get(image_url).status_code == 404
            assert reader.post("/api/v1/profile/people/search", json={"term": "new_author"},
                               headers=reader_headers).json()["items"] == []
    finally:
        teardown_registration(author, engine)


def test_legacy_posts_open_without_widening_historical_discussions(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), engine, _ = community
    source = make_post(author, author_headers, "Comunidad")
    become_friends(reader, reader_headers, author, author_headers, source)
    post = personal(author, author_headers, "Publicación anterior", audience="friends")
    path = f"{SOCIAL}/posts/{post}"
    old = reader.post(f"{path}/comments", headers=reader_headers, json={"body": "Comentario previo"}).json()["id"]
    assert reader.put(f"{path}/reaction", headers=reader_headers).status_code == 200
    assert neighbor.get(path).status_code == 404
    with Session(engine) as db:
        entity = db.get(Post, UUID(post))
        entity.members_since = datetime.now(UTC) - timedelta(seconds=2)
        entity.created_at = entity.members_since - timedelta(days=1)
        # Backdate previous interactions explicitly on both supported test dialects.
        previous = entity.created_at + timedelta(minutes=1)
        db.get(Comment, UUID(old)).created_at = previous
        db.scalar(select(Reaction).where(Reaction.post_id == entity.id)).created_at = previous
        db.commit()
    assert ids_of(home_page(neighbor)) == [post]
    assert neighbor.get(path).json()["reaction_count"] == 0
    assert neighbor.get(path).json()["comment_count"] == 0
    assert neighbor.get(f"/api/v1/profile/from-content/comment/{old}").status_code == 404
    assert neighbor.post(f"{path}/comments", headers=neighbor_headers, json={"body": "Comentario nuevo"}).status_code == 201
    assert [item["body"] for item in neighbor.get(f"{path}/comments").json()["items"]] == ["Comentario nuevo"]
    assert len(reader.get(f"{path}/comments").json()["items"]) == 2


def test_rank_friends_then_affinity_and_page_without_repeats(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), engine, ids = community
    friend_post = personal(author, author_headers, "Publicación de una amistad")
    become_friends(reader, reader_headers, author, author_headers, friend_post)
    relevant = personal(neighbor, neighbor_headers, "Publicación de un autor afín")
    unknown = personal(reader, reader_headers, "Publicación propia")
    # Reuse another member as a candidate without friendship or interaction.
    with Session(engine) as db:
        unit = db.scalar(select(UnitMembership.unit_id).where(UnitMembership.account_id == ids[0]))
    seed_account(engine, "other@example.com", unit)
    with TestClient(app) as other:
        auth = {"Origin": "http://localhost:5173", "X-CSRF-Token": login(other, "other@example.com")}
        newer = personal(other, auth, "Una publicación más reciente")
    with Session(engine) as db:
        earlier = datetime.now(UTC) - timedelta(hours=2)
        for post_id in (friend_post, relevant, unknown):
            post = db.get(Post, UUID(post_id))
            post.created_at = post.members_since = earlier
        db.commit()
    assert ids_of(home_page(reader)).index(newer) < ids_of(home_page(reader)).index(relevant)
    assert reader.put(f"{SOCIAL}/posts/{relevant}/reaction", headers=reader_headers).status_code == 200
    initial = home_page(reader)
    expected = ids_of(initial)
    assert expected.index(friend_post) < expected.index(relevant) < expected.index(newer)
    assert len(expected) == 4
    first = home_page(reader, limit=2)
    assert first["next_cursor"] is not None
    with Session(engine) as db:
        now = datetime.now(UTC) + timedelta(seconds=3)
        db.add(Post(author_account_id=ids[1], body="Fuera del corte", created_at=now, members_since=now))
        db.commit()
    second = home_page(reader, limit=2, **first["next_cursor"])
    assert ids_of(first) + ids_of(second) == expected
    assert second["next_cursor"] is None
    assert reader.get(HOME, params={"before_score": 5}).status_code == 422
