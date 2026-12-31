from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.community import CommunityPostPreference, OrganizationUnit, UnitMembership, UnitType
from tests import test_message_requests_api
from tests.test_account_blocks_api import ORIGIN, create_block, make_post
from tests.test_request_notifications_api import COMMUNITY, INBOX, inbox
from tests.test_message_requests_api import REQUESTS

community = test_message_requests_api.community
dated_community = test_message_requests_api.dated_community


def test_reaction_notifies_author_once_and_is_removed_when_unliked(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), _, _ = community
    post = make_post(author, author_headers, "Publicación para reaccionar")
    reaction = f"/api/v1/social/posts/{post}/reaction"
    assert author.put(reaction, headers=author_headers).status_code == 200
    assert inbox(author) == []
    for _ in range(2):
        assert reader.put(reaction, headers=reader_headers).status_code == 200
    notice, = inbox(author)
    assert notice["kind"] == "reaction" and notice["post_id"] == post
    assert not notice["read"]
    assert author.get(f"{INBOX}/summary").json()["unread_notifications"] is True
    assert inbox(reader) == inbox(neighbor) == []
    mark = f"{INBOX}/{notice['id']}/read"
    assert neighbor.put(mark, headers=neighbor_headers).status_code == 404
    assert author.put(mark, headers=author_headers).status_code == 204
    assert inbox(author)[0]["read"]
    assert reader.delete(reaction, headers=reader_headers).status_code == 200
    assert inbox(author) == []
    assert reader.put(reaction, headers=reader_headers).status_code == 200
    assert create_block(reader, reader_headers, post).status_code == 204
    assert inbox(author) == []


def test_opt_in_is_per_unit_and_leaving_revokes_inherited_access(community):
    (reader, author, neighbor), (reader_headers, author_headers, _), engine, ids = community
    with Session(engine) as db:
        branch_id = db.scalar(select(UnitMembership.unit_id).where(UnitMembership.account_id == ids[0]))
        stake = OrganizationUnit(name="Estaca de prueba", unit_type=UnitType.STAKE, country_code="AR")
        db.add(stake)
        db.flush()
        stake_id = stake.id
        db.get(OrganizationUnit, branch_id).parent_id = stake_id
        db.commit()

    branch = f"{COMMUNITY}/units/{branch_id}"
    parent = f"{COMMUNITY}/units/{stake_id}"
    for path in (branch, parent):
        assert reader.get(f"{path}/preferences").json() == {"notify_posts": False}
        assert reader.put(f"{path}/preferences", json={"notify_posts": True}, headers=ORIGIN).status_code == 403
    assert reader.delete(f"{parent}/membership", headers=reader_headers).status_code == 404
    make_post(author, author_headers, "Antes de activar")
    assert inbox(reader) == []

    assert reader.put(f"{branch}/preferences", json={"notify_posts": True}, headers=reader_headers).status_code == 200
    def parent_post(body):
        return author.post("/api/v1/social/posts", json={"body": body, "unit_id": str(stake_id)},
                           headers=author_headers)

    assert parent_post("Sin avisos de la estaca").status_code == 201
    assert inbox(reader) == []
    branch_post = make_post(author, author_headers, "Aviso de la rama")
    notice, = inbox(reader)
    assert notice["kind"] == "community_post" and notice["post_id"] == branch_post
    assert notice["unit_name"] == "Rama Centro"
    assert reader.put(f"{parent}/preferences", json={"notify_posts": True}, headers=reader_headers).status_code == 200
    parent_response = parent_post("Aviso de la estaca")
    assert parent_response.status_code == 201, parent_response.text
    assert [row["post_id"] for row in inbox(reader)] == [parent_response.json()["id"], branch_post]
    assert inbox(author) == inbox(neighbor) == []

    assert reader.put(f"{branch}/preferences", json={"notify_posts": False}, headers=reader_headers).status_code == 200
    assert reader.put(f"{branch}/preferences", json={"notify_posts": True}, headers=reader_headers).status_code == 200
    assert [row["post_id"] for row in inbox(reader)] == [parent_response.json()["id"]]

    assert reader.delete(f"{branch}/membership", headers=ORIGIN).status_code == 403
    assert reader.delete(f"{branch}/membership", headers=reader_headers).status_code == 204
    assert reader.get(f"{COMMUNITY}/units/me").json() == []
    assert reader.get(f"{branch}/preferences").status_code == 404
    assert reader.get(f"{parent}/preferences").status_code == 404
    assert inbox(reader) == []
    with Session(engine) as db:
        assert db.scalars(select(CommunityPostPreference).where(CommunityPostPreference.account_id == ids[0])).all() == []
    fresh = reader.post(f"{COMMUNITY}/membership-requests", json={"unit_id": str(branch_id)}, headers=reader_headers)
    assert fresh.status_code == 201, fresh.text


def test_new_messages_update_chat_indicator_without_notifications(dated_community):
    (sender, recipient, neighbor), (send_headers, receive_headers, _), _, _ = dated_community
    post = make_post(recipient, receive_headers, "Publicación")
    assert sender.post(REQUESTS, json={"kind": "post", "content_id": post}, headers=send_headers).status_code == 204
    chat = f"{REQUESTS}/{recipient.get(REQUESTS).json()['items'][0]['id']}"
    assert recipient.put(f"{chat}/accept", headers=receive_headers).status_code == 204
    sent = sender.post(f"{chat}/messages", json={"body": "Mensaje de prueba"}, headers=send_headers)
    assert sent.status_code == 201
    assert inbox(recipient) == inbox(neighbor) == []
    message_id = sent.json()["id"]
    assert recipient.put(f"{INBOX}/{message_id}/read", headers=receive_headers).status_code == 404
    assert recipient.get(f"{INBOX}/summary").json() == {
        "unread_notifications": False, "pending_friend_requests": False, "unread_messages": True,
    }
    assert sender.get(f"{chat}/messages").json()["seen_message_id"] is None
    assert recipient.put(f"{chat}/messages/read", json={"message_ids": [message_id]},
                         headers=receive_headers).status_code == 204
    assert sender.get(f"{chat}/messages").json()["seen_message_id"] == message_id
    assert recipient.get(f"{INBOX}/summary").json()["unread_messages"] is False
    assert inbox(recipient) == []
