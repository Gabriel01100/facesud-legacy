from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.media.storage import get_media_storage
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership
from app.models.post import Post
from app.models.profile import UserProfile
from tests import test_account_blocks_api
from tests.test_account_blocks_api import ORIGIN, SOCIAL, create_block, make_post
from tests.test_friends_community_feeds import make_hierarchy
from tests.test_photo_posts_api import MemoryStorage, photo

community = test_account_blocks_api.community
SEARCH = "/api/v1/profile/people/search"


def test_edit_replaces_photos_atomically_and_keeps_audience(community):
    (reader, author, outsider), (reader_headers, author_headers, _), engine, ids = community
    make_hierarchy(engine, ids)
    storage = MemoryStorage()
    app.dependency_overrides[get_media_storage] = lambda: storage
    created = author.post(
        f"{SOCIAL}/posts/with-images", data={"body": "Texto anterior"}, headers=author_headers,
        files=[("images", photo()), ("images", photo())],
    )
    assert created.status_code == 201, created.text
    post = created.json()
    path = f'{SOCIAL}/posts/{post["id"]}'
    keep, old = post["images"]
    draft = {"version": post["updated_at"], "body": "Texto nuevo", "keep_image_ids": keep["id"]}
    assert reader.patch(path, data=draft, headers=reader_headers).status_code == 404
    assert author.patch(path, data=draft, headers=ORIGIN).status_code == 403
    assert reader.post(f"{path}/comments", json={"body": "Sigue vigente"}, headers=reader_headers).status_code == 201

    storage.fail_after = 3
    failed = author.patch(path, data=draft, headers=author_headers, files=[("images", photo()), ("images", photo())])
    assert failed.status_code == 503
    assert len(storage.objects) == 2
    assert author.get(path).json()["body"] == "Texto anterior"
    assert reader.get(old["url"]).status_code == 200
    storage.fail_after = None

    edited = author.patch(path, data=draft, headers=author_headers, files={"images": photo()})
    assert edited.status_code == 200, edited.text
    updated = edited.json()
    assert updated["body"] == "Texto nuevo" and updated["comment_count"] == 1
    assert updated["created_at"] == post["created_at"] and updated["updated_at"] != post["updated_at"]
    assert len(updated["images"]) == len(storage.objects) == 2
    assert updated["images"][0]["id"] == keep["id"]
    assert reader.get(old["url"]).status_code == 404
    assert outsider.get(path).status_code == 404
    assert author.patch(path, data=draft, headers=author_headers).status_code == 409
    assert author.patch(path, data={"version": updated["updated_at"], "body": ""}, headers=author_headers).status_code == 422
    with Session(engine) as db:
        db.get(Post, UUID(post["id"])).hidden_at = datetime.now(UTC)
        db.commit()
    assert author.patch(path, data={**draft, "version": updated["updated_at"]}, headers=author_headers).status_code == 404


def test_search_finds_active_accounts_without_posts_and_respects_privacy(community):
    (reader, author, outsider), (reader_headers, author_headers, outsider_headers), engine, ids = community
    _, _, south = make_hierarchy(engine, ids)
    with Session(engine) as db:
        db.get(OrganizationUnit, UUID(south)).parent_id = None
        named = UserProfile(account_id=ids[2], display_name="Nombre único", username="sin_publicar", bio="Datos reservados")
        db.add(named)
        db.commit()
        person = str(named.id)
    search = reader.post(SEARCH, json={"term": "@SIN_PUBLICAR"}, headers=reader_headers)
    assert search.status_code == 200, search.text
    assert search.headers["cache-control"] == "no-store"
    assert search.json() == {
        "items": [{"id": person, "display_name": "Nombre único", "username": "sin_publicar", "avatar_url": None}],
        "next_offset": None,
    }
    assert reader.post(SEARCH, json={"term": "Nombre"}, headers=reader_headers).json() == search.json()
    assert reader.post(SEARCH, json={"term": "%_"}, headers=reader_headers).json()["items"] == []
    assert reader.post(SEARCH, json={"term": "@"}, headers=reader_headers).status_code == 422
    assert reader.post(SEARCH, json={"term": "Nombre"}, headers=ORIGIN).status_code == 403
    profile = f"/api/v1/profile/from-directory/{person}"
    detail = reader.get(profile)
    assert detail.status_code == 200 and detail.json()["bio"] is None
    params = {"kind": "person", "source_id": person}
    activity = "/api/v1/profile/activity/posts"
    assert reader.get(activity, params=params).json()["items"] == []

    post_id = make_post(author, author_headers, "Publicación del autor")
    assert outsider.post(f"{SOCIAL}/posts", json={"body": "Visible", "audience": "members"}, headers=outsider_headers).status_code == 201
    assert reader.get(activity, params=params).json()["items"][0]["body"] == "Visible"
    assert outsider.get(f"{SOCIAL}/posts/{post_id}").status_code == 404
    target = reader.get(activity, params=params).json()["items"][0]["id"]
    assert create_block(reader, reader_headers, target).status_code == 204
    assert reader.post(SEARCH, json={"term": "Nombre"}, headers=reader_headers).json()["items"] == []
    assert reader.get(profile).status_code == 404
    assert reader.get(activity, params=params).status_code == 404
    with Session(engine) as db:
        db.scalar(select(UnitMembership).where(UnitMembership.account_id == ids[0])).status = MembershipStatus.REVOKED
        db.commit()
    assert reader.post(SEARCH, json={"term": "Nombre"}, headers=reader_headers).json()["items"] == []
