from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import interactions
from app.models.comment import Comment
from app.models.community import MembershipStatus, UnitMembership
from app.models.post import Post
from tests.test_account_blocks_api import BLOCKS, ORIGIN, SOCIAL, create_block, make_post
from tests import test_account_blocks_api

community = test_account_blocks_api.community

INBOX = "/api/v1/notifications"


def comment_on(client, headers, post_id):
    response = client.post(f"{SOCIAL}/posts/{post_id}/comments", json={"body": "Comentario"}, headers=headers)
    assert response.status_code == 201
    return UUID(response.json()["id"])


def test_only_post_author_receives_notification_and_can_mark_it_read(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), _, _ = community
    post_id = make_post(author, author_headers, "Publicación")
    comment_on(author, author_headers, post_id)
    assert author.get(INBOX).json()["items"] == []
    comment_on(reader, reader_headers, post_id)
    assert reader.get(INBOX).json()["items"] == []
    assert neighbor.get(INBOX).json()["items"] == []

    inbox = author.get(INBOX)
    assert inbox.headers["Cache-Control"] == "no-store"
    assert "Cookie" in inbox.headers["Vary"]
    item, = inbox.json()["items"]
    assert set(item) == {"id", "kind", "post_id", "conversation_id", "unit_name", "created_at", "read"}
    assert item["kind"] == "comment"
    assert item["conversation_id"] is None and item["unit_name"] is None
    assert item["post_id"] == post_id
    assert item["read"] is False
    read_url = f'{INBOX}/{item["id"]}/read'
    assert neighbor.put(read_url, headers=neighbor_headers).status_code == 404
    assert author.put(read_url, headers=ORIGIN).status_code == 403
    assert author.put(read_url, headers=author_headers).status_code == 204
    assert author.put(read_url, headers=author_headers).status_code == 204
    assert author.get(INBOX).json()["items"][0]["read"] is True
    assert author.get(f"{SOCIAL}/posts/{post_id}").json()["comment_count"] == 2


def test_inbox_paginates_only_visible_notifications(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), engine, ids = community
    post_id = make_post(author, author_headers, "Publicación")
    first_comment = comment_on(reader, reader_headers, post_id)
    comment_on(neighbor, neighbor_headers, post_id)
    first_page = author.get(INBOX, params={"limit": 1}).json()
    first, = first_page["items"]
    assert first["id"] == first_page["next_before_id"]
    last_page = author.get(
        INBOX, params={"limit": 1, "before": first_page["next_before"], "before_id": first["id"]}
    ).json()
    last, = last_page["items"]
    assert first["id"] != last["id"]
    assert last_page["next_before_id"] is None

    with Session(engine) as db:
        db.get(Comment, first_comment).hidden_at = datetime.now(UTC)
        db.commit()
    assert len(author.get(INBOX).json()["items"]) == 1
    with Session(engine) as db:
        membership = db.scalar(select(UnitMembership).where(UnitMembership.account_id == ids[2]))
        membership.status = MembershipStatus.REVOKED
        db.commit()
    assert author.get(INBOX).json()["items"] == []


def test_block_and_moderation_revoke_access_to_existing_notices(community):
    (reader, author, _), (reader_headers, author_headers, _), engine, _ = community
    post_id = make_post(author, author_headers, "Publicación")
    comment_id = comment_on(reader, reader_headers, post_id)
    item, = author.get(INBOX).json()["items"]
    read_url = f'{INBOX}/{item["id"]}/read'
    assert create_block(author, author_headers, str(comment_id), "comment").status_code == 204
    assert author.get(INBOX).json()["items"] == []
    assert author.put(read_url, headers=author_headers).status_code == 404
    assert reader.get(f"{SOCIAL}/posts/{post_id}").status_code == 404
    block, = author.get(BLOCKS).json()["items"]
    assert author.delete(f'{BLOCKS}/{block["id"]}', headers=author_headers).status_code == 204
    assert author.get(INBOX).json()["items"] == [item]

    with Session(engine) as db:
        db.get(Post, UUID(post_id)).hidden_at = datetime.now(UTC)
        db.commit()
    assert author.get(INBOX).json()["items"] == []
    assert author.get(f"{SOCIAL}/posts/{post_id}").status_code == 404


def test_delete_comment_removes_notification(community):
    (reader, author, _), (reader_headers, author_headers, _), _, _ = community
    post_id = make_post(author, author_headers, "Publicación")
    comment_id = comment_on(reader, reader_headers, post_id)
    event, = author.get(INBOX).json()["items"]
    assert reader.delete(f"{SOCIAL}/comments/{comment_id}", headers=reader_headers).status_code == 204
    assert author.get(INBOX).json()["items"] == []
    assert author.put(f'{INBOX}/{event["id"]}/read', headers=author_headers).status_code == 404


def test_failure_to_record_notice_rolls_back_comment(community, monkeypatch):
    (reader, author, _), (reader_headers, author_headers, _), _, _ = community
    post_id = make_post(author, author_headers, "Publicación")

    def fail(*args, **kwargs):
        raise RuntimeError("notification persistence failed")

    monkeypatch.setattr(interactions, "notify_post_author", fail)
    with pytest.raises(RuntimeError, match="notification persistence failed"):
        comment_on(reader, reader_headers, post_id)
    assert author.get(f"{SOCIAL}/posts/{post_id}/comments").json()["items"] == []
    assert author.get(INBOX).json()["items"] == []
