from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus, UnitType
from tests import test_account_blocks_api
from tests.test_account_blocks_api import ORIGIN, SOCIAL, create_block, make_post

community = test_account_blocks_api.community
FRIENDS = "/api/v1/friends"


def make_hierarchy(engine, ids):
    with Session(engine) as db:
        stake = OrganizationUnit(name="Estaca Varela", unit_type=UnitType.STAKE, country_code="AR")
        db.add(stake)
        db.flush()
        memberships = [db.scalar(select(UnitMembership).where(UnitMembership.account_id == id_)) for id_ in ids]
        north = db.get(OrganizationUnit, memberships[0].unit_id)
        north.parent_id = stake.id
        south = OrganizationUnit(name="Otra rama", unit_type=UnitType.BRANCH, country_code="AR", parent_id=stake.id)
        db.add(south)
        db.flush()
        memberships[2].unit_id = south.id
        result = str(north.id), str(stake.id), str(south.id)
        db.commit()
        return result


def feed(client, **params):
    response = client.get(f"{SOCIAL}/feed", params=params)
    assert response.status_code == 200
    return {item["id"] for item in response.json()["items"]}


def publish_in(client, headers, unit_id):
    response = client.post(f"{SOCIAL}/posts", json={"body": "Publicación", "unit_id": unit_id}, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def test_community_picker_and_ancestor_scope_keep_sibling_posts_private(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), engine, ids = community
    north, stake, south = make_hierarchy(engine, ids)
    accessible = reader.get("/api/v1/community/units/me").json()
    assert {item["id"] for item in accessible} == {north, stake}
    assert reader.get("/api/v1/community/access").json() == {"can_review": False}
    assert reader.get("/api/v1/community/review/requests").status_code == 403

    local = make_post(author, author_headers, "Rama del lector")
    shared = publish_in(neighbor, neighbor_headers, stake)
    private = publish_in(neighbor, neighbor_headers, south)
    assert feed(reader, unit_id=north) == {local}
    assert feed(reader, unit_id=stake) == {shared}
    assert feed(reader, unit_id=south) == set()
    assert reader.get(f"{SOCIAL}/posts/{private}").status_code == 404
    forbidden = reader.post(f"{SOCIAL}/posts", json={"body": "Sin permiso", "unit_id": south}, headers=reader_headers)
    assert forbidden.status_code == 403

    comments = f"{SOCIAL}/posts/{shared}/comments"
    assert reader.post(comments, json={"body": "Comentario en estaca"}, headers=reader_headers).status_code == 201
    assert reader.put(f"{SOCIAL}/posts/{shared}/reaction", headers=reader_headers).status_code == 200
    assert neighbor.get(comments).json()["items"][0]["body"] == "Comentario en estaca"
    assert neighbor.get("/api/v1/notifications").json()["items"][0]["post_id"] == shared


def test_friend_feed_requires_acceptance_and_does_not_grant_unit_access(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), engine, ids = community
    _, stake, south = make_hierarchy(engine, ids)
    author_post = make_post(author, author_headers, "Miembro sin amistad")
    own_post = make_post(reader, reader_headers, "Mi publicación")
    shared = publish_in(neighbor, neighbor_headers, stake)
    private = publish_in(neighbor, neighbor_headers, south)
    payload = {"kind": "post", "content_id": shared}
    own_personal = reader.post(
        f"{SOCIAL}/posts", json={"body": "Mi post personal", "audience": "friends"}, headers=reader_headers
    ).json()["id"]
    friend_personal = neighbor.post(
        f"{SOCIAL}/posts", json={"body": "Post personal", "audience": "friends"}, headers=neighbor_headers
    ).json()["id"]
    assert feed(reader, friends_only=True) == {own_personal}
    assert reader.post(FRIENDS, json=payload, headers=ORIGIN).status_code == 403
    assert reader.post(FRIENDS, json={**payload, "content_id": own_post}, headers=reader_headers).status_code == 422
    assert reader.post(FRIENDS, json={**payload, "content_id": private}, headers=reader_headers).status_code == 404
    for _ in range(2):
        assert reader.post(FRIENDS, json=payload, headers=reader_headers).status_code == 204
    request, = neighbor.get(FRIENDS).json()["items"]
    assert request["state"] == "incoming"
    assert reader.get(FRIENDS).json()["items"][0]["state"] == "outgoing"
    url = f'{FRIENDS}/{request["id"]}'
    assert reader.put(f"{url}/accept", headers=reader_headers).status_code == 404
    assert author.put(f"{url}/accept", headers=author_headers).status_code == 404
    assert feed(reader, friends_only=True) == {own_personal}

    assert neighbor.put(f"{url}/accept", headers=neighbor_headers).status_code == 204
    assert feed(reader, friends_only=True) == {own_personal, friend_personal}
    assert feed(neighbor, friends_only=True) == {own_personal, friend_personal}
    assert reader.get(f"{SOCIAL}/posts/{private}").status_code == 404
    summaries = reader.get(
        f"{SOCIAL}/interactions", params={"friends_only": True, "post_ids": [author_post, own_post, shared, private, friend_personal]}
    ).json()
    assert set(summaries) == {friend_personal}
    assert author.delete(url, headers=author_headers).status_code == 204
    assert feed(reader, friends_only=True) == {own_personal, friend_personal}

    assert create_block(reader, reader_headers, shared).status_code == 204
    assert feed(reader, friends_only=True) == {own_personal}
    assert neighbor.get(FRIENDS).json()["items"] == []
    assert reader.delete(url, headers=reader_headers).status_code == 204
    assert not neighbor.get(FRIENDS).json()["items"]


def test_inactive_parent_stops_access_to_ancestors(community):
    (reader, _, neighbor), (_, _, neighbor_headers), engine, ids = community
    north, stake, _ = make_hierarchy(engine, ids)
    shared = publish_in(neighbor, neighbor_headers, stake)
    with Session(engine) as db:
        unit = db.get(OrganizationUnit, UUID(stake))
        unit.status = UnitStatus.INACTIVE
        db.commit()
    assert {item["id"] for item in reader.get("/api/v1/community/units/me").json()} == {north}
    assert reader.get(f"{SOCIAL}/posts/{shared}").status_code == 404


def test_personal_post_and_comments_stay_available_to_friends_without_a_community(community):
    (reader, author, neighbor), (reader_headers, author_headers, _), engine, ids = community
    source = make_post(author, author_headers, "Comunidad")
    assert reader.post(FRIENDS, json={"kind": "post", "content_id": source}, headers=reader_headers).status_code == 204
    request, = author.get(FRIENDS).json()["items"]
    assert author.put(f'{FRIENDS}/{request["id"]}/accept', headers=author_headers).status_code == 204
    with Session(engine) as db:
        for account_id in ids[:2]:
            link = db.scalar(select(UnitMembership).where(UnitMembership.account_id == account_id))
            link.status = MembershipStatus.REVOKED
        db.commit()

    response = author.post(f"{SOCIAL}/posts", json={"body": "Privado", "audience": "friends"}, headers=author_headers)
    assert response.status_code == 201
    post_id = response.json()["id"]
    assert feed(reader, friends_only=True) == {post_id}
    assert feed(neighbor, friends_only=True) == set()
    comments = f"{SOCIAL}/posts/{post_id}/comments"
    assert reader.post(comments, json={"body": "Solo amigos"}, headers=reader_headers).status_code == 201
    assert reader.put(f"{SOCIAL}/posts/{post_id}/reaction", headers=reader_headers).status_code == 200
    assert author.get(comments).json()["items"][0]["body"] == "Solo amigos"
    assert author.get("/api/v1/notifications").json()["items"][0]["post_id"] == post_id
    assert neighbor.get(f"{SOCIAL}/posts/{post_id}").status_code == 404
    assert author.delete(f'{FRIENDS}/{request["id"]}', headers=author_headers).status_code == 204
    assert reader.get(f"{SOCIAL}/posts/{post_id}").status_code == 404
    assert author.get(comments).json()["items"] == []
