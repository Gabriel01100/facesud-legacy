from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.community import OrganizationUnit, UnitType
from app.models.identity import Account, UserSession
from tests import test_account_blocks_api, test_message_requests_api
from tests.test_account_blocks_api import ORIGIN, create_block, make_post
from tests.test_comment_notifications_api import INBOX, comment_on
from tests.test_message_requests_api import REQUESTS

community = test_account_blocks_api.community
dated_community = test_message_requests_api.dated_community
FRIENDS = "/api/v1/friends"
COMMUNITY = "/api/v1/community"


def inbox(client):
    response = client.get(INBOX)
    assert response.status_code == 200
    return response.json()["items"]


def test_community_notifies_only_current_reviewers_then_the_applicant(community, monkeypatch):
    (applicant, reviewer, neighbor), (applicant_headers, reviewer_headers, neighbor_headers), engine, ids = community
    with Session(engine) as db:
        unit = OrganizationUnit(name="Estaca Sur", unit_type=UnitType.STAKE, country_code="AR")
        db.add(unit)
        reviewer_email = db.get(Account, ids[1]).email_normalized
        applicant_email = db.get(Account, ids[0]).email_normalized
        db.flush()
        unit_id = str(unit.id)
        db.commit()
    monkeypatch.setattr(settings, "community_reviewer_emails", f"{reviewer_email},{applicant_email}")

    response = applicant.post(f"{COMMUNITY}/membership-requests", json={"unit_id": unit_id}, headers=applicant_headers)
    assert response.status_code == 201
    assert inbox(applicant) == inbox(neighbor) == []
    notice, = inbox(reviewer)
    assert notice["kind"] == "community_request"
    assert notice["unit_name"] == "Estaca Sur"
    assert notice["post_id"] is None and notice["conversation_id"] is None
    assert applicant_email not in str(notice)
    read_url = f'{INBOX}/{notice["id"]}/read'
    assert neighbor.put(read_url, headers=neighbor_headers).status_code == 404

    monkeypatch.setattr(settings, "community_reviewer_emails", applicant_email)
    assert inbox(reviewer) == []
    assert reviewer.put(read_url, headers=reviewer_headers).status_code == 404
    monkeypatch.setattr(settings, "community_reviewer_emails", reviewer_email)
    assert reviewer.put(read_url, headers=ORIGIN).status_code == 403
    assert reviewer.put(read_url, headers=reviewer_headers).status_code == 204
    assert inbox(reviewer)[0]["read"] is True

    review_url = f'{COMMUNITY}/review/requests/{response.json()["id"]}'
    approval = reviewer.post(review_url, json={"decision": "approved", "note": "Nota privada"}, headers=reviewer_headers)
    assert approval.status_code == 200
    assert inbox(reviewer) == inbox(neighbor) == []
    accepted, = inbox(applicant)
    assert accepted["kind"] == "community_accepted"
    assert accepted["unit_name"] == "Estaca Sur"
    assert "Nota privada" not in str(accepted)
    assert reviewer.post(review_url, json={"decision": "approved"}, headers=reviewer_headers).status_code == 409
    assert inbox(applicant) == [accepted]


@pytest.mark.parametrize(("path", "kind"), [(REQUESTS, "message"), (FRIENDS, "friend")])
def test_contact_notices_are_private_and_idempotent(dated_community, path, kind):
    (sender, recipient, neighbor), (sender_headers, recipient_headers, neighbor_headers), _, _ = dated_community
    post_id = make_post(recipient, recipient_headers, "Publicación visible")
    payload = {"kind": "post", "content_id": post_id}
    for _ in range(2):
        assert sender.post(path, json=payload, headers=sender_headers).status_code == 204
    incoming, = inbox(recipient)
    assert incoming["kind"] == f"{kind}_request"
    assert inbox(sender) == inbox(neighbor) == []
    read_url = f'{INBOX}/{incoming["id"]}/read'
    assert neighbor.put(read_url, headers=neighbor_headers).status_code == 404
    request, = recipient.get(path).json()["items"]
    for _ in range(2):
        assert recipient.put(f'{path}/{request["id"]}/accept', headers=recipient_headers).status_code == 204
    assert inbox(recipient) == []
    assert recipient.put(read_url, headers=recipient_headers).status_code == 404
    accepted, = inbox(sender)
    assert accepted["kind"] == f"{kind}_accepted"
    assert accepted["conversation_id"] == (request["id"] if kind == "message" else None)
    accepted_url = f'{INBOX}/{accepted["id"]}/read'
    assert sender.put(accepted_url, headers=sender_headers).status_code == 204
    assert sender.put(accepted_url, headers=sender_headers).status_code == 204
    assert inbox(sender)[0]["read"] is True

    assert create_block(sender, sender_headers, post_id).status_code == 204
    assert inbox(sender) == []
    assert sender.put(accepted_url, headers=sender_headers).status_code == 404


def test_pagination_combines_requests_and_comments(dated_community):
    (sender, recipient, _), (sender_headers, recipient_headers, _), _, _ = dated_community
    post_id = make_post(recipient, recipient_headers, "Publicación")
    comment_on(sender, sender_headers, post_id)
    assert sender.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=sender_headers).status_code == 204
    latest = recipient.get(INBOX, params={"limit": 1}).json()
    first, = latest["items"]
    assert first["kind"] == "message_request"
    previous = recipient.get(
        INBOX, params={"limit": 1, "before": latest["next_before"], "before_id": latest["next_before_id"]}
    ).json()
    comment, = previous["items"]
    assert comment["kind"] == "comment" and comment["post_id"] == post_id
    assert previous["next_before_id"] is None



def test_workspace_summary_keeps_friend_requests_pending_until_resolved(dated_community):
    (sender, recipient, neighbor), (sender_headers, recipient_headers, _), _, _ = dated_community
    post_id = make_post(recipient, recipient_headers, "Publicación")
    assert sender.post(FRIENDS, json={"kind": "post", "content_id": post_id}, headers=sender_headers).status_code == 204
    summary_url = f"{INBOX}/summary"
    empty = {"unread_notifications": False, "pending_friend_requests": False, "unread_messages": False}

    summary = recipient.get(summary_url)
    assert summary.json() == {**empty, "unread_notifications": True, "pending_friend_requests": True}
    assert summary.headers["Cache-Control"] == "no-store"
    assert "Cookie" in summary.headers["Vary"]
    assert sender.get(summary_url).json() == neighbor.get(summary_url).json() == empty

    notice, = inbox(recipient)
    assert recipient.put(f'{INBOX}/{notice["id"]}/read', headers=recipient_headers).status_code == 204
    assert recipient.get(summary_url).json() == {**empty, "pending_friend_requests": True}

    request, = recipient.get(FRIENDS).json()["items"]
    assert recipient.put(f'{FRIENDS}/{request["id"]}/accept', headers=recipient_headers).status_code == 204
    assert recipient.get(summary_url).json() == empty
    assert sender.get(summary_url).json() == {**empty, "unread_notifications": True}


def test_workspace_summary_of_unread_messages_is_private_and_passive(dated_community):
    (sender, recipient, neighbor), (sender_headers, recipient_headers, _), engine, ids = dated_community
    post_id = make_post(recipient, recipient_headers, "Publicación")
    assert sender.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=sender_headers).status_code == 204
    summary_url = f"{INBOX}/summary"
    assert recipient.get(summary_url).json()["unread_messages"] is False
    request, = recipient.get(REQUESTS).json()["items"]
    url = f'{REQUESTS}/{request["id"]}'
    assert recipient.put(f"{url}/accept", headers=recipient_headers).status_code == 204
    first = sender.post(f"{url}/messages", json={"body": "Hola"}, headers=sender_headers)
    assert first.status_code == 201

    with Session(engine) as db:
        session = db.scalar(select(UserSession).where(UserSession.account_id == ids[1]))
        session.last_seen_at = datetime.now(UTC) - timedelta(minutes=5)
        db.commit()
        session_id, last_seen = session.id, session.last_seen_at

    assert recipient.get(summary_url).json()["unread_messages"] is True
    assert sender.get(summary_url).json()["unread_messages"] is False
    assert neighbor.get(summary_url).json()["unread_messages"] is False
    with Session(engine) as db:
        assert db.get(UserSession, session_id).last_seen_at == last_seen

    assert recipient.put(f"{url}/messages/read", json={"message_ids": [first.json()["id"]]},
                         headers=recipient_headers).status_code == 204
    assert recipient.get(summary_url).json()["unread_messages"] is False
    assert sender.post(f"{url}/messages", json={"body": "Otro"}, headers=sender_headers).status_code == 201
    assert create_block(sender, sender_headers, post_id).status_code == 204
    assert recipient.get(summary_url).json()["unread_messages"] is False


def test_inbox_refreshes_do_not_extend_the_session(dated_community):
    (client, _, _), _, engine, ids = dated_community
    with Session(engine) as db:
        session = db.scalar(select(UserSession).where(UserSession.account_id == ids[0]))
        session.last_seen_at = datetime.now(UTC) - timedelta(minutes=5)
        db.commit()
        session_id, last_seen = session.id, session.last_seen_at

    for path in (INBOX, f"{INBOX}/warnings", FRIENDS, REQUESTS):
        response = client.get(path, params={"passive": "true"})
        assert response.status_code == 200, path
        assert "no-store" in response.headers["cache-control"]
        with Session(engine) as db:
            assert db.get(UserSession, session_id).last_seen_at == last_seen, path

    assert client.get(INBOX).status_code == 200
    with Session(engine) as db:
        assert db.get(UserSession, session_id).last_seen_at > last_seen


def test_notification_read_batch_keeps_new_and_other_accounts_notices_unread(dated_community):
    (sender, recipient, neighbor), (sender_headers, recipient_headers, neighbor_headers), _, _ = dated_community
    post_id = make_post(recipient, recipient_headers, "Publicación")
    neighbor_post = make_post(neighbor, neighbor_headers, "Otra publicación")
    comment_on(sender, sender_headers, post_id)
    assert sender.post(FRIENDS, json={"kind": "post", "content_id": post_id}, headers=sender_headers).status_code == 204
    loaded = inbox(recipient)
    assert {item["kind"] for item in loaded} == {"comment", "friend_request"}
    comment_on(sender, sender_headers, post_id)
    comment_on(sender, sender_headers, neighbor_post)
    foreign, = inbox(neighbor)
    ids = [item["id"] for item in loaded]
    payload = {"notification_ids": [*ids, foreign["id"]]}
    path = f"{INBOX}/read"

    assert recipient.put(path, json=payload, headers=ORIGIN).status_code == 403
    assert recipient.put(path, json={"notification_ids": []}, headers=recipient_headers).status_code == 422
    for _ in range(2):
        assert recipient.put(path, json=payload, headers=recipient_headers).status_code == 204
    assert {item["id"] for item in inbox(recipient) if item["read"]} == set(ids)
    assert sum(not item["read"] for item in inbox(recipient)) == 1
    assert inbox(neighbor) == [foreign]
    summary = recipient.get(f"{INBOX}/summary").json()
    assert summary["unread_notifications"] is True
    assert summary["pending_friend_requests"] is True
