from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import UserSession
from tests import test_account_blocks_api
from tests.test_account_blocks_api import SOCIAL, create_block, make_post

community = test_account_blocks_api.community


def test_live_interactions_returns_current_counts_only_for_visible_posts(community):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), _, _ = community
    post_id = make_post(author, author_headers, "Publicación")
    third_party_post = make_post(neighbor, neighbor_headers, "Otra publicación")
    endpoint = f"{SOCIAL}/interactions"
    params = {"post_ids": [post_id, third_party_post, str(uuid4())]}

    assert reader.get(endpoint, params=params).json()[post_id]["comment_count"] == 0
    for text in ("Primero", "Segundo", "Último"):
        response = neighbor.post(
            f"{SOCIAL}/posts/{post_id}/comments", json={"body": text}, headers=neighbor_headers
        )
        assert response.status_code == 201
    assert neighbor.put(f"{SOCIAL}/posts/{post_id}/reaction", headers=neighbor_headers).status_code == 200
    assert reader.put(f"{SOCIAL}/posts/{post_id}/reaction", headers=reader_headers).status_code == 200

    response = reader.get(endpoint, params=params)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert set(response.json()) == {post_id, third_party_post}
    assert response.json()[post_id] == {"comment_count": 3, "reaction_count": 2, "is_reacted": True}

    recent = reader.get(f"{SOCIAL}/posts/{post_id}/comments", params={"limit": 2, "latest": "true"}).json()
    assert recent["has_more"] is True
    # Both orderings are deterministic even when the database assigns equal timestamps.
    oldest = reader.get(f"{SOCIAL}/posts/{post_id}/comments", params={"limit": 3}).json()["items"]
    assert recent["items"] == oldest[-2:]

    assert create_block(reader, reader_headers, third_party_post).status_code == 204
    refreshed = reader.get(endpoint, params=params).json()
    assert list(refreshed) == [post_id]
    assert refreshed[post_id] == {"comment_count": 0, "reaction_count": 1, "is_reacted": True}
    assert reader.get(endpoint, params={"post_ids": [post_id] * 51}).status_code == 422

def test_background_refresh_does_not_extend_session_inactivity(community):
    (reader, author, _), (_, author_headers, _), engine, ids = community
    post_id = make_post(author, author_headers, "Publicación")
    with Session(engine) as db:
        session = db.scalar(select(UserSession).where(UserSession.account_id == ids[0]))
        session.last_seen_at = datetime.now(UTC) - timedelta(minutes=3)
        db.commit()
        previous = session.last_seen_at

    assert reader.get(f"{SOCIAL}/interactions", params={"post_ids": [post_id]}).status_code == 200
    comments = f"{SOCIAL}/posts/{post_id}/comments"
    assert reader.get(comments, params={"background": "true", "latest": "true"}).status_code == 200
    with Session(engine) as db:
        session = db.scalar(select(UserSession).where(UserSession.account_id == ids[0]))
        assert session.last_seen_at == previous

    assert reader.get(comments, params={"latest": "true"}).status_code == 200
    with Session(engine) as db:
        session = db.scalar(select(UserSession).where(UserSession.account_id == ids[0]))
        assert session.last_seen_at > previous
