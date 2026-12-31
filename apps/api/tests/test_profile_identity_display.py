from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.community import UnitMembership
from tests import test_account_blocks_api, test_message_requests_api
from tests.test_account_blocks_api import make_post

community = test_account_blocks_api.community
dated_community = test_message_requests_api.dated_community


def test_identity_display_applies_to_existing_content_and_social_views(dated_community):
    (reader, author, _), (reader_headers, author_headers, _), engine, ids = dated_community
    profile = "/api/v1/profile/me"
    assert author.patch(profile, headers=author_headers, json={
        "display_name": "Nombre de prueba", "username": "autora",
    }).json()["identity_display"] == "both"
    post_id = make_post(author, author_headers, "Publicación de prueba")
    post_url = f"/api/v1/social/posts/{post_id}"
    assert author.post(f"{post_url}/comments", headers=author_headers, json={"body": "Comentario de prueba"}).status_code == 201

    with Session(engine) as db:
        unit_id = db.scalar(select(UnitMembership.unit_id).where(UnitMembership.account_id == ids[1]))

    target = {"kind": "post", "content_id": post_id}
    friends = "/api/v1/friends"
    messages = "/api/v1/messaging/requests"
    for path in (friends, messages):
        assert reader.post(path, headers=reader_headers, json=target).status_code == 204
        received, = author.get(path).json()["items"]
        assert author.put(f'{path}/{received["id"]}/accept', headers=author_headers).status_code == 204

    cases = [
        ("name", ("Nombre de prueba", None)),
        ("username", (None, "autora")),
        ("both", ("Nombre de prueba", "autora")),
    ]
    for mode, expected in cases:
        updated = author.patch(profile, headers=author_headers, json={"identity_display": mode})
        assert updated.status_code == 200
        assert updated.json()["identity_display"] == mode
        assert (updated.json()["display_name"], updated.json()["username"]) == ("Nombre de prueba", "autora")
        assert author.get("/api/v1/auth/me").json()["username"] == "autora"

        detail = reader.get(f"/api/v1/profile/from-content/post/{post_id}").json()
        post = reader.get(post_url).json()
        comment, = reader.get(f"{post_url}/comments").json()["items"]
        friendship, = reader.get(friends).json()["items"]
        conversation, = reader.get(messages).json()["items"]
        directory = reader.get(f"/api/v1/community/units/{unit_id}/members").json()
        search, = reader.post(
            "/api/v1/profile/people/search", headers=reader_headers, json={"term": "autora"},
        ).json()["items"]
        for identity in (detail, post["author"], comment["author"], friendship, conversation, search):
            assert (identity["display_name"], identity["username"]) == expected
        assert {"display_name": expected[0], "username": expected[1]} in directory

    assert author.patch(profile, headers=author_headers, json={"identity_display": "invalid"}).status_code == 422
    assert author.patch(profile, headers=author_headers, json={
        "display_name": None, "identity_display": "name",
    }).status_code == 200
    assert reader.get(post_url).json()["author"]["username"] == "autora"
