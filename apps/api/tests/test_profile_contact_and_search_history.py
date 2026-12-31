from datetime import date

from sqlalchemy.orm import Session

from app.models.identity import Account
from app.models.profile import UserProfile
from tests import test_account_blocks_api
from tests.test_account_blocks_api import ORIGIN, create_block, make_post
from tests.test_friends_community_feeds import FRIENDS

community = test_account_blocks_api.community
SEARCH = "/api/v1/profile/people/search"
HISTORY = "/api/v1/profile/people/history"
CONTACT = "/api/v1/profile/contact"
MESSAGES = "/api/v1/messaging/requests"


def test_recent_people_searches_are_private_deduplicated_and_limited(community):
    (reader, author, _), (reader_headers, author_headers, _), _, _ = community
    for index in range(6):
        assert reader.post(SEARCH, headers=reader_headers, json={"term": f"Persona {index}"}).status_code == 200
    assert reader.get(HISTORY).json() == [f"Persona {i}" for i in (5, 4, 3, 2, 1)]
    assert reader.post(SEARCH, headers=reader_headers, json={"term": "@PERSONA 2"}).status_code == 200
    assert reader.post(SEARCH, params={"offset": 20}, headers=reader_headers, json={"term": "Página"}).status_code == 200
    assert reader.get(HISTORY).json() == ["@PERSONA 2", "Persona 5", "Persona 4", "Persona 3", "Persona 1"]
    assert reader.get(HISTORY).headers["cache-control"] == "no-store"
    assert author.post(SEARCH, headers=author_headers, json={"term": "Mi búsqueda"}).status_code == 200
    assert author.get(HISTORY).json() == ["Mi búsqueda"]
    assert reader.delete(HISTORY, headers=ORIGIN).status_code == 403
    assert reader.delete(HISTORY, headers=reader_headers).status_code == 204
    assert reader.get(HISTORY).json() == []
    assert author.get(HISTORY).json() == ["Mi búsqueda"]


def test_profile_contact_uses_consent_and_existing_age_and_block_rules(community):
    (reader, author, outsider), (reader_headers, author_headers, _), engine, ids = community
    with Session(engine) as db:
        for id_ in ids[:2]:
            db.get(Account, id_).birth_date = date(1995, 1, 1)
        db.get(Account, ids[2]).birth_date = date(2012, 1, 1)
        profile = db.query(UserProfile).filter_by(account_id=ids[1]).one()
        profile.username = "contact_author"
        profile_id = str(profile.id)
        db.commit()
    target = {"kind": "person", "source_id": profile_id}
    assert reader.get(CONTACT, params=target).json() == {
        "friendship": "none", "messaging": "none", "conversation_id": None,
    }
    assert reader.post(CONTACT, headers=ORIGIN, json={**target, "action": "friendship"}).status_code == 403
    assert reader.post(CONTACT, headers=reader_headers,
                       json={**target, "action": "friendship"}).json()["friendship"] == "outgoing"
    source = make_post(reader, reader_headers, "Publicación para abrir el perfil")
    incoming = {"kind": "post", "source_id": source}
    assert author.get(CONTACT, params=incoming).json()["friendship"] == "incoming"
    assert author.post(CONTACT, headers=author_headers,
                       json={**incoming, "action": "accept_friendship"}).json()["friendship"] == "accepted"
    friendship, = reader.get(FRIENDS).json()["items"]
    friend = {"kind": "friend", "source_id": friendship["id"]}

    assert outsider.get(CONTACT, params=target).json()["messaging"] == "unavailable"
    assert outsider.get(CONTACT, params=friend).status_code == 404
    assert reader.post(CONTACT, headers=reader_headers, json={**target, "action": "message"}).json() == {
        "friendship": "accepted", "messaging": "outgoing", "conversation_id": None,
    }
    assert author.get(CONTACT, params=incoming).json()["messaging"] == "incoming"
    request, = author.get(MESSAGES).json()["items"]
    path = f'{MESSAGES}/{request["id"]}'
    assert reader.get(path).status_code == 404
    assert author.put(f"{path}/accept", headers=author_headers).status_code == 204
    assert reader.get(CONTACT, params=friend).json() == {
        "friendship": "accepted", "messaging": "accepted", "conversation_id": request["id"],
    }
    assert reader.get(path).json()["state"] == "accepted"
    assert outsider.get(path).status_code == 404
    author_post = make_post(author, author_headers, "Publicación para bloqueo")
    assert create_block(reader, reader_headers, author_post).status_code == 204
    assert author.get(path).status_code == 404
    assert reader.get(CONTACT, params=target).status_code == 404
    assert reader.post(CONTACT, headers=reader_headers, json={**target, "action": "message"}).status_code == 404
