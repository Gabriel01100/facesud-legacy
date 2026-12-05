from datetime import UTC, datetime
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.models.post import Post
from tests import test_account_blocks_api
from tests.test_account_blocks_api import SOCIAL, create_block, make_post
from tests.test_friends_community_feeds import FRIENDS, make_hierarchy
from tests.test_home_feed_api import become_friends, personal
from tests.test_photo_posts_api import photo

community = test_account_blocks_api.community
ACTIVITY = "/api/v1/profile/activity"
COLLECTIONS = "/api/v1/spiritual/collections"


def page(client, section, **params):
    response = client.get(f"{ACTIVITY}/{section}", params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def ids(items):
    return {item["id"] for item in items}


def collection(client, headers, name, visibility):
    response = client.post(COLLECTIONS, json={"name": name, "visibility": visibility}, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def test_activity_uses_the_source_permissions_and_each_posts_audience(community):
    (reader, owner, outsider), (reader_headers, owner_headers, outsider_headers), engine, accounts = community
    make_hierarchy(engine, accounts)
    community_id = make_post(owner, owner_headers, "De la rama")
    own = make_post(reader, reader_headers, "De la lectora")
    friends_id = personal(owner, owner_headers, "Para amistades", audience="friends")
    public_id = personal(owner, owner_headers, "Para miembros")
    photo_upload = owner.post(f"{SOCIAL}/posts/with-images", data={"audience": "community", "body": "Con texto y foto"},
                              files={"images": photo()}, headers=owner_headers)
    assert photo_upload.status_code == 201, photo_upload.text
    picture = photo_upload.json()
    hidden_id = personal(owner, owner_headers, "Oculto")
    with Session(engine) as db:
        db.get(Post, UUID(hidden_id)).hidden_at = datetime.now(UTC)
        db.commit()
    all_owner = {community_id, friends_id, public_id, picture["id"]}
    assert ids(page(owner, "posts")["items"]) == all_owner
    assert ids(page(reader, "posts")["items"]) == {own}

    target = {"kind": "post", "source_id": public_id}
    assert ids(page(reader, "posts", **target)["items"]) == all_owner - {friends_id}
    assert ids(page(outsider, "posts", **target)["items"]) == {public_id}
    assert page(outsider, "posts", photos_only=True, **target)["items"] == []
    photo_item, = page(reader, "posts", photos_only=True, **target)["items"]
    assert photo_item["id"] == picture["id"]
    assert reader.get(photo_item["images"][0]["url"]).status_code == 200
    assert outsider.get(photo_item["images"][0]["url"]).status_code == 404
    assert outsider.get(f"{ACTIVITY}/posts", params={"kind": "post", "source_id": community_id}).status_code == 404

    comment = owner.post(f"{SOCIAL}/posts/{public_id}/comments", json={"body": "Autor visible"}, headers=owner_headers)
    assert comment.status_code == 201
    assert ids(page(reader, "posts", kind="comment", source_id=comment.json()["id"])["items"]) == all_owner - {friends_id}
    become_friends(reader, reader_headers, owner, owner_headers, public_id)
    friendship, = reader.get(FRIENDS).json()["items"]
    first = page(reader, "posts", kind="friend", source_id=friendship["id"], limit=2)
    second = page(reader, "posts", kind="friend", source_id=friendship["id"], limit=2,
                  before=first["next_before"], before_id=first["next_before_id"])
    assert len(first["items"] + second["items"]) == 4 and second["next_before"] is None
    assert ids(first["items"] + second["items"]) == all_owner
    assert reader.get(f"{ACTIVITY}/posts", params={"kind": "friend"}).status_code == 422

    public = collection(owner, owner_headers, "Abierta", "public")
    private = collection(owner, owner_headers, "Privada", "private")
    collection(outsider, outsider_headers, "De otra persona", "public")
    assert ids(page(owner, "collections")["items"]) == {public}
    assert ids(page(outsider, "collections", **target)["items"]) == {public}
    assert private not in ids(page(reader, "collections", kind="friend", source_id=friendship["id"])["items"])
    assert create_block(reader, reader_headers, public_id).status_code == 204
    for section in ("posts", "collections"):
        assert reader.get(f"{ACTIVITY}/{section}", params=target).status_code == 404
        assert reader.get(f"{ACTIVITY}/{section}", params={"kind": "friend", "source_id": friendship["id"]}).status_code == 404
    with TestClient(app) as anonymous:
        assert anonymous.get(f"{ACTIVITY}/posts").status_code == 401
