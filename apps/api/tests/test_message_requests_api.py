from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.community import MembershipStatus, UnitMembership
from tests import test_account_blocks_api
from tests.test_account_blocks_api import BLOCKS, ORIGIN, create_block, make_post

community = test_account_blocks_api.community
REQUESTS = "/api/v1/messaging/requests"


def test_message_request_is_private_and_requires_recipient_consent(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), _, _ = community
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
    assert author.put(f"{url}/accept", headers=author_headers).status_code == 204
    assert reader.get(REQUESTS).json()["items"][0]["state"] == "accepted"
    assert neighbor.delete(url, headers=neighbor_headers).status_code == 204
    assert reader.get(REQUESTS).json()["items"][0]["state"] == "accepted"
    assert author.delete(url, headers=author_headers).status_code == 204
    assert reader.get(REQUESTS).json()["items"] == []


def test_messages_require_current_shared_access_and_respect_blocks(community):
    (reader, author, _), (reader_headers, author_headers, _), engine, ids = community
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


def test_private_conversation_requires_flag_consent_and_current_access(community, monkeypatch):
    from app.api import messaging

    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), _, _ = community
    post_id = make_post(author, author_headers, "Publicación")
    assert reader.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=reader_headers).status_code == 204
    request, = author.get(REQUESTS).json()["items"]
    consent = f'{REQUESTS}/{request["id"]}/accept'
    messages = f'{REQUESTS}/{request["id"]}/messages'

    monkeypatch.setattr(messaging, "PRIVATE_CHAT_ENABLED", False)
    assert reader.get(messages).status_code == 403
    assert not reader.get(REQUESTS).json()["chat_enabled"]
    monkeypatch.setattr(messaging, "PRIVATE_CHAT_ENABLED", True)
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
