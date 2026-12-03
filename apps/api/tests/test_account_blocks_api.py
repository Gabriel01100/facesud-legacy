from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitType
from app.models.profile import UserProfile
from tests.test_social_feed_api import build_clients, cleanup, login, seed_account

BLOCKS = "/api/v1/safety/blocks"
SOCIAL = "/api/v1/social"
ORIGIN = {"Origin": "http://localhost:5173"}


@pytest.fixture
def community(monkeypatch, tmp_path):
    clients, engine = build_clients()
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    try:
        with Session(engine) as db:
            unit = OrganizationUnit(name="Rama Centro", unit_type=UnitType.BRANCH, country_code="AR")
            db.add(unit)
            db.flush()
            unit_id = unit.id
            db.commit()

        emails = ["reader@example.com", "author@example.com", "neighbor@example.com"]
        ids = [seed_account(engine, email, unit_id) for email in emails]
        with Session(engine) as db:
            db.add(UserProfile(account_id=ids[1], display_name="Autora"))
            db.commit()
        headers = [
            {**ORIGIN, "X-CSRF-Token": login(client, email)}
            for client, email in zip(clients, emails)
        ]
        yield clients, headers, engine, ids
    finally:
        cleanup(clients, engine)


def make_post(client, headers, body):
    response = client.post(f"{SOCIAL}/posts", json={"body": body}, headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def create_block(client, headers, target, kind="post"):
    return client.post(BLOCKS, json={"target_kind": kind, "target_id": target}, headers=headers)


def test_block_is_bidirectional_and_owner_can_undo_it(community):
    (reader, author, neighbor), (reader_headers, author_headers, _), _, _ = community
    reader_post = make_post(reader, reader_headers, "Del lector")
    author_post = make_post(author, author_headers, "De la autora")
    image = BytesIO()
    Image.new("RGB", (4, 4)).save(image, format="PNG")
    response = author.post(
        f"{SOCIAL}/posts/{author_post}/media",
        files={"file": ("foto.png", image.getvalue(), "image/png")},
        headers=author_headers,
    )
    assert response.status_code == 201
    media_url = response.json()["url"]
    assert reader.get(media_url).status_code == 200
    assert create_block(reader, reader_headers, reader_post).status_code == 422
    assert create_block(reader, ORIGIN, author_post).status_code == 403
    assert create_block(reader, reader_headers, author_post).status_code == 204

    assert reader.get(media_url).status_code == 404
    assert neighbor.get(media_url).status_code == 200
    assert author.get(f"{SOCIAL}/posts/{reader_post}/comments").status_code == 404
    assert reader.put(f"{SOCIAL}/posts/{author_post}/reaction", headers=reader_headers).status_code == 404
    assert author.post(
        f"{SOCIAL}/posts/{reader_post}/comments", json={"body": "Texto"}, headers=author_headers
    ).status_code == 404
    assert {post["id"] for post in reader.get(f"{SOCIAL}/feed").json()["items"]} == {reader_post}
    assert {post["id"] for post in author.get(f"{SOCIAL}/feed").json()["items"]} == {author_post}
    assert {post["id"] for post in neighbor.get(f"{SOCIAL}/feed").json()["items"]} == {reader_post, author_post}
    assert author.get(BLOCKS).json()["items"] == []

    page = reader.get(BLOCKS)
    assert page.headers["Cache-Control"] == "no-store"
    assert "Cookie" in page.headers["Vary"]
    block, = page.json()["items"]
    assert set(block) == {"id", "display_name", "username"}
    assert block["display_name"] == "Autora"
    url = f'{BLOCKS}/{block["id"]}'
    assert reader.delete(url, headers=ORIGIN).status_code == 403
    assert author.delete(url, headers=author_headers).status_code == 204
    assert reader.get(media_url).status_code == 404
    assert reader.delete(url, headers=reader_headers).status_code == 204
    assert reader.delete(url, headers=reader_headers).status_code == 204
    assert reader.get(BLOCKS).json()["items"] == []
    assert reader.get(media_url).status_code == 200
    assert author.get(f"{SOCIAL}/posts/{reader_post}/comments").status_code == 200


def test_block_from_comment_filters_shared_discussions_and_counts(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), _, _ = community
    shared_post = make_post(neighbor, neighbor_headers, "Publicación compartida")
    comments = f"{SOCIAL}/posts/{shared_post}/comments"
    reactions = f"{SOCIAL}/posts/{shared_post}/reaction"
    for client, headers in [(reader, reader_headers), (author, author_headers)]:
        assert client.post(comments, json={"body": "Comentario"}, headers=headers).status_code == 201
        assert client.put(reactions, headers=headers).status_code == 200
    author_comment = next(comment for comment in author.get(comments).json()["items"] if comment["is_mine"])
    assert create_block(reader, reader_headers, author_comment["id"], "comment").status_code == 204
    assert create_block(reader, reader_headers, author_comment["id"], "comment").status_code == 404
    for client in (reader, author):
        own_comment, = client.get(comments).json()["items"]
        assert own_comment["is_mine"]
        post, = client.get(f"{SOCIAL}/feed").json()["items"]
        assert post["comment_count"] == post["reaction_count"] == 1
    assert len(neighbor.get(comments).json()["items"]) == 2
    post, = neighbor.get(f"{SOCIAL}/feed").json()["items"]
    assert post["comment_count"] == post["reaction_count"] == 2

    report = reader.post(
        "/api/v1/moderation/reports",
        json={"reason": "spam", "target_kind": "comment", "target_id": author_comment["id"]},
        headers=reader_headers,
    )
    assert report.status_code == 404


def test_block_list_is_paginated_and_membership_revocation_keeps_only_opaque_ids(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), engine, ids = community
    for client, headers in [(author, author_headers), (neighbor, neighbor_headers)]:
        assert create_block(reader, reader_headers, make_post(client, headers, "Texto visible")).status_code == 204

    first = reader.get(BLOCKS, params={"limit": 1}).json()
    first_item, = first["items"]
    assert first["next_after"] == first_item["id"]
    last = reader.get(BLOCKS, params={"limit": 1, "after": first["next_after"]}).json()
    last_item, = last["items"]
    assert first_item["id"] != last_item["id"]
    assert last["next_after"] is None

    with Session(engine) as db:
        membership = db.scalar(select(UnitMembership).where(UnitMembership.account_id == ids[0]))
        membership.status = MembershipStatus.REVOKED
        db.commit()
    items = reader.get(BLOCKS).json()["items"]
    assert {item["id"] for item in items} == {first_item["id"], last_item["id"]}
    assert all(item["display_name"] is None and item["username"] is None for item in items)
    assert reader.delete(f'{BLOCKS}/{first_item["id"]}', headers=reader_headers).status_code == 204
