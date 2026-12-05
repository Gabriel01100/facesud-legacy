from datetime import UTC, datetime
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models.comment import Comment
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus, UnitType
from app.models.profile import UserProfile
from tests import test_account_blocks_api
from tests.test_account_blocks_api import BLOCKS, SOCIAL, create_block, make_post

community = test_account_blocks_api.community


def profile_url(kind, content_id):
    return f"/api/v1/profile/from-content/{kind}/{content_id}"


def test_profile_card_returns_approved_fields_and_protects_avatar(community):
    (reader, author, _), (_, author_headers, _), engine, ids = community
    with Session(engine) as db:
        profile = db.scalar(select(UserProfile).where(UserProfile.account_id == ids[1]))
        profile.username = "autora"
        profile.bio = "Biografía privada"
        db.commit()

    post_id = make_post(author, author_headers, "Publicación")
    url = profile_url("post", post_id)
    image = BytesIO()
    Image.new("RGB", (8, 8)).save(image, format="PNG")
    uploaded = author.post(
        "/api/v1/profile/me/avatar", files={"file": ("avatar.png", image.getvalue(), "image/png")},
        headers=author_headers,
    )
    assert uploaded.status_code == 201
    response = reader.get(url)
    assert response.status_code == 200
    assert response.json() == {
        "display_name": "Autora", "username": "autora", "bio": "Biografía privada",
        "avatar_url": f"{url}/avatar", "calling": None, "member_label": "member", "mission": None, "presentation": None,
    }
    avatar = reader.get(f"{url}/avatar")
    assert avatar.status_code == 200
    assert avatar.headers["Content-Type"] == "image/webp"
    assert avatar.headers["Cache-Control"] == "private, no-store"
    assert response.headers["Cache-Control"] == "no-store"
    assert "Cookie" in response.headers["Vary"]
    assert reader.get("/api/v1/profile/autora").status_code == 404
    assert reader.get(f"/api/v1/profile/{ids[1]}").status_code == 404
    with TestClient(app) as anonymous:
        assert anonymous.get(url).status_code == 401
        assert anonymous.get(f"{url}/avatar").status_code == 401

    comment = author.post(f"{SOCIAL}/posts/{post_id}/comments", headers=author_headers, json={"body": "Comentario"})
    assert comment.status_code == 201
    comment_url = profile_url("comment", comment.json()["id"])
    assert reader.get(comment_url).json() == {**response.json(), "avatar_url": f"{comment_url}/avatar"}
    assert reader.get(f"{comment_url}/avatar").content == avatar.content
    with Session(engine) as db:
        db.get(Comment, UUID(comment.json()["id"])).hidden_at = datetime.now(UTC)
        db.commit()
    assert reader.get(comment_url).status_code == 404
    assert reader.get(f"{comment_url}/avatar").status_code == 404
    assert reader.get(url).status_code == 200


@pytest.mark.parametrize("change", ["viewer_revoked", "author_revoked", "different_unit", "inactive_unit"])
def test_profile_uses_live_community_permissions(community, change):
    (reader, author, _), (_, author_headers, _), engine, ids = community
    url = profile_url("post", make_post(author, author_headers, "Publicación"))
    assert reader.get(url).status_code == 200
    with Session(engine) as db:
        account_id = ids[1] if change == "author_revoked" else ids[0]
        membership = db.scalar(select(UnitMembership).where(UnitMembership.account_id == account_id))
        if change == "different_unit":
            another_unit = OrganizationUnit(name="Rama Sur", unit_type=UnitType.BRANCH, country_code="AR")
            db.add(another_unit)
            db.flush()
            membership.unit_id = another_unit.id
        elif change == "inactive_unit":
            db.get(OrganizationUnit, membership.unit_id).status = UnitStatus.INACTIVE
        else:
            membership.status = MembershipStatus.REVOKED
        db.commit()

    response = reader.get(url)
    assert response.status_code == 404
    assert response.json() == reader.get(profile_url("post", uuid4())).json()


def test_profile_honors_bilateral_block_and_content_deletion(community):
    (reader, author, _), (reader_headers, author_headers, _), _, _ = community
    reader_post = make_post(reader, reader_headers, "Del lector")
    author_post = make_post(author, author_headers, "De la autora")
    assert reader.get(profile_url("post", author_post)).status_code == 200
    assert create_block(reader, reader_headers, author_post).status_code == 204
    assert reader.get(profile_url("post", author_post)).status_code == 404
    assert author.get(profile_url("post", reader_post)).status_code == 404
    block, = reader.get(BLOCKS).json()["items"]
    assert reader.delete(f'{BLOCKS}/{block["id"]}', headers=reader_headers).status_code == 204
    assert reader.get(profile_url("post", author_post)).status_code == 200
    assert author.delete(f"{SOCIAL}/posts/{author_post}", headers=author_headers).status_code == 204
    assert reader.get(profile_url("post", author_post)).status_code == 404


def test_profile_details_are_editable_and_friend_view_requires_an_active_friendship(community):
    (reader, author, neighbor), (reader_headers, author_headers, _), _, _ = community
    mission = {"place": "Córdoba", "start": "2017-02-01", "end": "2019-01-31"}
    update = {"calling": "  Instructor   de jóvenes ", "member_label": "jas", "mission": mission}
    saved = author.patch("/api/v1/profile/me", json=update, headers=author_headers)
    assert saved.status_code == 200
    assert saved.json()["calling"] == "Instructor de jóvenes"
    assert saved.json()["member_label"] == "jas"
    assert saved.json()["mission"] == mission
    assert author.patch("/api/v1/profile/me", json={"mission": {"place": "Incompleta"}}, headers=author_headers).status_code == 422
    assert author.patch(
        "/api/v1/profile/me", json={"mission": {**mission, "end": "2016-12-31"}}, headers=author_headers
    ).status_code == 422
    assert author.patch("/api/v1/profile/me", json={"member_label": "otro"}, headers=author_headers).status_code == 422

    post_id = make_post(author, author_headers, "Perfil con datos")
    visible = reader.get(profile_url("post", post_id)).json()
    assert visible["mission"] == mission
    assert visible["presentation"] is None
    assert set(visible) == {
        "display_name", "username", "bio", "avatar_url", "calling", "member_label", "mission", "presentation",
    }

    path = "/api/v1/friends"
    assert reader.post(path, json={"kind": "post", "content_id": post_id}, headers=reader_headers).status_code == 204
    friendship, = author.get(path).json()["items"]
    id_ = friendship["id"]
    friend_profile = f"/api/v1/profile/from-friend/{id_}"
    assert reader.get(friend_profile).status_code == 404
    assert author.put(f"{path}/{id_}/accept", headers=author_headers).status_code == 204
    assert reader.get(friend_profile).json() == visible
    assert reader.get(friend_profile).headers["Cache-Control"] == "no-store"
    assert neighbor.get(friend_profile).status_code == 404
    assert create_block(reader, reader_headers, post_id).status_code == 204
    assert reader.get(friend_profile).status_code == 404
    assert reader.get(f"{friend_profile}/avatar").status_code == 404

    cleared = author.patch("/api/v1/profile/me", json={"mission": None}, headers=author_headers)
    assert cleared.status_code == 200
    assert cleared.json()["mission"] is None
    assert cleared.json()["calling"] == "Instructor de jóvenes"


def test_presentation_follows_profile_access_and_can_be_cleared(community):
    (reader, author, _), (reader_headers, author_headers, _), _, _ = community
    base = "/api/v1/profile"
    presentation = {
        "member_activity": "inactive", "presentation_age": 31,
        "temple_recommend": False, "marital_status": "widowed",
    }
    saved = author.patch(f"{base}/me", json={"presentation": presentation}, headers=author_headers)
    assert saved.status_code == 200
    assert saved.json()["presentation"] == presentation
    assert "birth_date" not in saved.json()
    post_id = make_post(author, author_headers, "Perfil")
    url = profile_url("post", post_id)
    # The reader can open profiles in this community before becoming a friend.
    assert reader.get(url).json()["presentation"] == presentation
    assert author.patch(
        f"{base}/me", json={"presentation": {"presentation_age": 9}}, headers=author_headers,
    ).status_code == 422
    changed = author.patch(f"{base}/me", json={"presentation": {"marital_status": None}}, headers=author_headers)
    assert changed.json()["presentation"] == {**presentation, "marital_status": None}
    assert author.patch(f"{base}/me", json={"presentation": None}, headers=author_headers).status_code == 200
    assert reader.get(url).json()["presentation"] is None
    assert create_block(reader, reader_headers, post_id).status_code == 204
    assert reader.get(url).status_code == 404
