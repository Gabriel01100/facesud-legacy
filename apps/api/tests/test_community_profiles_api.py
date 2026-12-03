from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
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


def test_profile_card_only_returns_fields_already_visible_from_the_content(community):
    (reader, author, _), (_, author_headers, _), engine, ids = community
    with Session(engine) as db:
        profile = db.scalar(select(UserProfile).where(UserProfile.account_id == ids[1]))
        profile.username = "autora"
        profile.bio = "Biografía privada"
        db.commit()

    post_id = make_post(author, author_headers, "Publicación")
    url = profile_url("post", post_id)
    response = reader.get(url)
    assert response.status_code == 200
    assert response.json() == {"display_name": "Autora", "username": "autora"}
    assert response.headers["Cache-Control"] == "no-store"
    assert "Cookie" in response.headers["Vary"]
    assert reader.get("/api/v1/profile/autora").status_code == 404
    assert reader.get(f"/api/v1/profile/{ids[1]}").status_code == 404
    with TestClient(app) as anonymous:
        assert anonymous.get(url).status_code == 401

    comment = author.post(f"{SOCIAL}/posts/{post_id}/comments", headers=author_headers, json={"body": "Comentario"})
    assert comment.status_code == 201
    comment_url = profile_url("comment", comment.json()["id"])
    assert reader.get(comment_url).json() == response.json()
    with Session(engine) as db:
        db.get(Comment, UUID(comment.json()["id"])).hidden_at = datetime.now(UTC)
        db.commit()
    assert reader.get(comment_url).status_code == 404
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
