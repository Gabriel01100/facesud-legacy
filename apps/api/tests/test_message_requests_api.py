from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from uuid import UUID

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.identity.age import birthday_cutoff
from app.models.identity import Account
from app.models.private_message import PrivateMessage
from app.models.community import MembershipStatus, UnitMembership
from tests import test_account_blocks_api
from tests.test_account_blocks_api import BLOCKS, ORIGIN, create_block, make_post


community = test_account_blocks_api.community


@pytest.fixture
def dated_community(community):
    _, _, engine, ids = community
    with Session(engine) as db:
        for id_ in ids:
            db.get(Account, id_).birth_date = date(1990, 6, 15)
        db.commit()
    return community

REQUESTS = "/api/v1/messaging/requests"


def test_message_request_is_private_and_requires_recipient_consent(dated_community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), _, _ = dated_community
    post_id = make_post(author, author_headers, "Publicación visible")
    data = {"kind": "post", "content_id": post_id}
    assert reader.post(REQUESTS, json=data, headers=ORIGIN).status_code == 403
    assert reader.post(REQUESTS, json=data, headers=reader_headers).status_code == 204
    assert reader.post(REQUESTS, json=data, headers=reader_headers).status_code == 204
    assert neighbor.get(REQUESTS).json()["items"] == []
    received = author.get(REQUESTS)
    assert received.headers["Cache-Control"] == "no-store"
    request, = received.json()["items"]
    assert request["state"] == "incoming"
    assert reader.get(REQUESTS).json()["items"][0]["state"] == "outgoing"
    url = f'{REQUESTS}/{request["id"]}'
    assert reader.put(f"{url}/accept", headers=reader_headers).status_code == 404
    assert neighbor.put(f"{url}/accept", headers=neighbor_headers).status_code == 404
    assert author.get(REQUESTS, params={"section": "conversations"}).json()["items"] == []
    assert author.get(REQUESTS, params={"section": "requests"}).json()["items"][0]["id"] == request["id"]
    assert author.put(f"{url}/accept", headers=author_headers).status_code == 204
    assert author.get(REQUESTS, params={"section": "requests"}).json()["items"] == []
    assert author.get(REQUESTS, params={"section": "conversations"}).json()["items"][0]["id"] == request["id"]
    assert reader.get(REQUESTS).json()["items"][0]["state"] == "accepted"
    assert neighbor.delete(url, headers=neighbor_headers).status_code == 204
    assert reader.get(REQUESTS).json()["items"][0]["state"] == "accepted"
    assert author.delete(url, headers=author_headers).status_code == 204
    assert reader.get(REQUESTS).json()["items"] == []


def test_conversation_avatar_requires_consent_participation_and_current_access(dated_community):
    (reader, author, neighbor), (reader_headers, author_headers, _), _, _ = dated_community
    image = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(image, format="PNG")
    uploaded = author.post(
        "/api/v1/profile/me/avatar", files={"file": ("avatar.png", image.getvalue(), "image/png")},
        headers=author_headers,
    )
    assert uploaded.status_code == 201

    post_id = make_post(author, author_headers, "Publicación")
    assert reader.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=reader_headers).status_code == 204
    request, = reader.get(REQUESTS).json()["items"]
    url = f'{REQUESTS}/{request["id"]}'
    avatar_url = f"{url}/avatar"
    assert request["avatar_url"] is None
    assert reader.get(avatar_url).status_code == 404
    assert author.put(f"{url}/accept", headers=author_headers).status_code == 204

    assert reader.get(url).json()["avatar_url"] == avatar_url
    assert reader.get(REQUESTS, params={"section": "conversations"}).json()["items"][0]["avatar_url"] == avatar_url
    response = reader.get(avatar_url)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    assert "no-store" in response.headers["cache-control"]
    assert response.content == author.get("/api/v1/profile/me/avatar").content
    assert neighbor.get(avatar_url).status_code == 404
    assert author.get(url).json()["avatar_url"] is None
    assert author.get(avatar_url).status_code == 404

    assert create_block(reader, reader_headers, post_id).status_code == 204
    assert reader.get(avatar_url).status_code == 404


def test_messages_require_current_shared_access_and_respect_blocks(dated_community):
    (reader, author, _), (reader_headers, author_headers, _), engine, ids = dated_community
    post_id = make_post(author, author_headers, "Publicación")
    data = {"kind": "post", "content_id": post_id}
    assert reader.post(REQUESTS, json=data, headers=reader_headers).status_code == 204
    request, = author.get(REQUESTS).json()["items"]
    url = f'{REQUESTS}/{request["id"]}/accept'
    assert create_block(reader, reader_headers, post_id).status_code == 204
    assert author.get(REQUESTS).json()["items"] == []
    assert reader.get(REQUESTS).json()["items"] == []
    assert author.put(url, headers=author_headers).status_code == 404
    block, = reader.get(BLOCKS).json()["items"]
    assert reader.delete(f'{BLOCKS}/{block["id"]}', headers=reader_headers).status_code == 204
    with Session(engine) as db:
        link = db.scalar(select(UnitMembership).where(UnitMembership.account_id == ids[0]))
        link.status = MembershipStatus.REVOKED
        db.commit()
    assert reader.post(REQUESTS, json=data, headers=reader_headers).status_code == 404
    assert author.get(REQUESTS).json()["items"] == []
    assert author.put(url, headers=author_headers).status_code == 404


def test_private_conversation_requires_consent_and_current_access(dated_community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), _, _ = dated_community
    post_id = make_post(author, author_headers, "Publicación")
    assert reader.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=reader_headers).status_code == 204
    request, = author.get(REQUESTS).json()["items"]
    consent = f'{REQUESTS}/{request["id"]}/accept'
    messages = f'{REQUESTS}/{request["id"]}/messages'

    assert reader.get(REQUESTS).json()["needs_birth_date"] is False
    assert reader.get(messages).status_code == 404
    assert reader.post(messages, json={"body": "Antes"}, headers=reader_headers).status_code == 404
    assert author.put(consent, headers=author_headers).status_code == 204

    assert neighbor.get(messages).status_code == 404
    assert neighbor.post(messages, json={"body": "Tercero"}, headers=neighbor_headers).status_code == 404
    assert reader.post(messages, json={"body": "Sin CSRF"}, headers=ORIGIN).status_code == 403
    assert reader.post(messages, json={"body": " "}, headers=reader_headers).status_code == 422
    first = reader.post(messages, json={"body": "Hola"}, headers=reader_headers)
    assert first.status_code == 201
    assert author.post(messages, json={"body": "Hola, ¿cómo estás?"}, headers=author_headers).status_code == 201
    last = reader.get(messages, params={"limit": 1}).json()
    assert last["items"][0]["is_mine"] is False
    assert reader.get(messages, params={"before": last["next_before"]}).json()["items"] == [first.json()]
    assert create_block(reader, reader_headers, post_id).status_code == 204
    assert author.get(messages).status_code == 404
    assert author.post(messages, json={"body": "Bloqueado"}, headers=author_headers).status_code == 404


@pytest.mark.parametrize(
    ("left_age", "right_age", "allowed"),
    [(12, 16, True), (16, 17, False), (17, 16, False), (17, 17, True), (17, 31, True),
     (31, 17, True), (17, 32, False), (32, 17, False), (18, 50, True), (50, 18, True)],
)
def test_chat_age_policy_is_symmetric_and_does_not_limit_community_comments(
    community, monkeypatch, left_age, right_age, allowed
):
    (reader, author, _), (reader_headers, author_headers, _), engine, ids = community
    today = date(2026, 12, 3)
    monkeypatch.setattr("app.messaging.age_policy.age_policy_date", lambda: today)
    with Session(engine) as db:
        db.get(Account, ids[0]).birth_date = birthday_cutoff(today, left_age)
        db.get(Account, ids[1]).birth_date = birthday_cutoff(today, right_age)
        db.commit()

    post_id = make_post(author, author_headers, "Publicación")
    comments = f"/api/v1/social/posts/{post_id}/comments"
    assert reader.post(comments, json={"body": "Comentario público en la unidad"}, headers=reader_headers).status_code == 201
    assert author.get(comments).status_code == 200
    request = reader.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=reader_headers)
    assert request.status_code == (204 if allowed else 404)
    assert "birth_date" not in request.text
    if allowed:
        item, = author.get(REQUESTS).json()["items"]
        assert set(item) == {"id", "display_name", "username", "state", "avatar_url"}


def test_existing_accounts_complete_birth_date_before_messaging(community):
    (reader, author, _), (reader_headers, author_headers, _), _, _ = community
    post_id = make_post(author, author_headers, "Publicación")
    data = {"kind": "post", "content_id": post_id}
    assert reader.get(REQUESTS).json()["needs_birth_date"] is True
    assert reader.post(REQUESTS, json=data, headers=reader_headers).status_code == 404
    path = "/api/v1/auth/me/birth-date"
    valid = {"birth_date": "1990-01-01"}
    assert reader.put(path, json=valid, headers=ORIGIN).status_code == 403
    assert reader.put(path, json=valid, headers=reader_headers).status_code == 204
    assert reader.put(path, json=valid, headers=reader_headers).status_code == 204
    assert reader.put(path, json={"birth_date": "1988-01-01"}, headers=reader_headers).status_code == 409
    assert reader.get(REQUESTS).json()["needs_birth_date"] is False
    assert reader.post(REQUESTS, json=data, headers=reader_headers).status_code == 404
    assert author.put(path, json=valid, headers=author_headers).status_code == 204
    assert reader.post(REQUESTS, json=data, headers=reader_headers).status_code == 204
    assert "birth_date" not in reader.get("/api/v1/auth/me").json()
    assert "birth_date" not in reader.get("/api/v1/profile/me").json()


def test_birthday_can_revoke_existing_conversation_access(community, monkeypatch):
    (reader, author, _), (reader_headers, author_headers, _), engine, ids = community
    today = date(2026, 12, 3)
    monkeypatch.setattr("app.messaging.age_policy.age_policy_date", lambda: today)
    with Session(engine) as db:
        db.get(Account, ids[0]).birth_date = birthday_cutoff(today, 17)
        db.get(Account, ids[1]).birth_date = birthday_cutoff(today, 32) + timedelta(days=1)
        db.commit()
    post_id = make_post(author, author_headers, "Publicación")
    assert reader.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=reader_headers).status_code == 204
    item, = author.get(REQUESTS).json()["items"]
    url = f'{REQUESTS}/{item["id"]}'
    assert author.put(f"{url}/accept", headers=author_headers).status_code == 204
    assert reader.post(f"{url}/messages", json={"body": "Hola"}, headers=reader_headers).status_code == 201

    today += timedelta(days=1)
    assert reader.get(REQUESTS).json()["items"] == []
    assert author.get(f"{url}/messages").status_code == 404
    assert reader.post(f"{url}/messages", json={"body": "Otro"}, headers=reader_headers).status_code == 404
    assert author.put(f"{url}/accept", headers=author_headers).status_code == 404


def test_conversation_forward_paging_does_not_skip_a_burst(dated_community):
    (reader, author, _), (reader_headers, author_headers, _), engine, ids = dated_community
    post_id = make_post(author, author_headers, "Publicación")
    assert reader.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=reader_headers).status_code == 204
    request, = author.get(REQUESTS).json()["items"]
    identifier = UUID(request["id"])
    route = f"{REQUESTS}/{identifier}"
    assert author.put(f"{route}/accept", headers=author_headers).status_code == 204
    messages = f"{route}/messages"
    assert reader.get(messages).json()["items"] == []

    first = datetime(2026, 1, 1, tzinfo=UTC)
    with Session(engine) as db:
        for index in range(35):
            db.add(PrivateMessage(
                id=UUID(int=index + 1), request_id=identifier, sender_id=ids[1], body=f"Mensaje {index + 1}",
                created_at=first,
            ))
        db.commit()

    oldest = reader.get(messages, params={"forward": "true"}).json()
    assert [item["body"] for item in oldest["items"]] == [f"Mensaje {n}" for n in range(1, 31)]
    assert oldest["next_after"] == oldest["items"][-1]["id"]
    newer = reader.get(messages, params={"after": oldest["next_after"]}).json()
    assert [item["body"] for item in newer["items"]] == [f"Mensaje {n}" for n in range(31, 36)]
    assert newer["next_after"] is None
    assert reader.get(messages, params={"after": newer["items"][-1]["id"]}).json()["items"] == []
    assert reader.get(messages, params={"after": oldest["next_after"], "before": newer["items"][-1]["id"]}).status_code == 422


def test_read_receipts_only_record_messages_read_by_the_recipient(dated_community):
    (sender, recipient, outsider), (sender_headers, recipient_headers, outsider_headers), _, _ = dated_community
    post_id = make_post(recipient, recipient_headers, "Contenido visible")
    assert sender.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=sender_headers).status_code == 204
    request_id = recipient.get(REQUESTS).json()["items"][0]["id"]
    path = f"{REQUESTS}/{request_id}/messages"
    assert recipient.put(f"{REQUESTS}/{request_id}/accept", headers=recipient_headers).status_code == 204
    first = sender.post(path, json={"body": "Primero"}, headers=sender_headers).json()
    second = sender.post(path, json={"body": "Segundo"}, headers=sender_headers).json()
    payload = {"message_ids": [second["id"]]}
    assert recipient.get(path).json()["items"][-1]["is_read"] is False
    assert sender.get(path).json()["seen_message_id"] is None
    assert outsider.put(f"{path}/read", json=payload, headers=outsider_headers).status_code == 404
    assert sender.put(f"{path}/read", json=payload, headers=sender_headers).status_code == 204
    assert sender.get(path).json()["seen_message_id"] is None
    assert recipient.put(f"{path}/read", json=payload, headers=ORIGIN).status_code == 403
    assert recipient.put(f"{path}/read", json=payload, headers=recipient_headers).status_code == 204
    assert recipient.put(f"{path}/read", json=payload, headers=recipient_headers).status_code == 204
    receipt = sender.get(path, params={"after": second["id"]}).json()
    assert receipt["items"] == [] and receipt["seen_message_id"] == second["id"]
    original = sender.get(path, params={"before": second["id"]}).json()["items"][0]
    assert original["id"] == first["id"] and original["is_read"] is False
    assert create_block(sender, sender_headers, post_id).status_code == 204
    assert recipient.put(f"{path}/read", json=payload, headers=recipient_headers).status_code == 404
