import os
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitType
from app.models.moderation import ContentReport
from tests.test_social_feed_api import build_clients, cleanup, login, seed_account

MODERATION = "/api/v1/moderation"
SOCIAL = "/api/v1/social"
ORIGIN = {"Origin": "http://localhost:5173"}


@pytest.fixture
def scenario(monkeypatch, tmp_path):
    clients, engine = build_clients()
    monkeypatch.setattr(settings, "media_storage_path", str(tmp_path))
    try:
        with Session(engine) as db:
            north = OrganizationUnit(name="Rama Norte", unit_type=UnitType.BRANCH, country_code="AR")
            south = OrganizationUnit(name="Rama Sur", unit_type=UnitType.BRANCH, country_code="AR")
            db.add_all([north, south])
            db.flush()
            north_id, south_id = north.id, south.id
            db.commit()

        author_id = seed_account(engine, "author@example.com", north_id)
        reviewer_id = seed_account(engine, "reviewer@example.com", north_id)
        outsider_id = seed_account(engine, "outsider@example.com", south_id)
        monkeypatch.setattr(settings, "moderation_unit_accounts", {north_id: {reviewer_id}, south_id: {outsider_id}})
        monkeypatch.setattr(settings, "community_reviewer_emails", "author@example.com")
        headers = [
            {**ORIGIN, "X-CSRF-Token": login(client, email)}
            for client, email in zip(clients, ("author@example.com", "reviewer@example.com", "outsider@example.com"))
        ]
        post = clients[0].post(f"{SOCIAL}/posts", json={"body": "Una publicación"}, headers=headers[0])
        assert post.status_code == 201
        yield clients, headers, engine, post.json()["id"], author_id, reviewer_id
    finally:
        cleanup(clients, engine)


def report(client, headers, target_id, kind="post"):
    return client.post(
        f"{MODERATION}/reports",
        json={"target_kind": kind, "target_id": target_id, "reason": "spam", "note": "  Revisar esto  "},
        headers=headers,
    )


def resolve(client, headers, report_id, decision):
    return client.post(
        f"{MODERATION}/queue/{report_id}/resolve",
        json={"decision": decision, "note": "Revisado en la unidad"},
        headers=headers,
    )


def test_hide_post_revokes_feed_interactions_and_media_and_records_resolution(scenario):
    (author, reviewer, outsider), (author_headers, reviewer_headers, outsider_headers), engine, post_id, author_id, reviewer_id = scenario
    comments_url = f"{SOCIAL}/posts/{post_id}/comments"
    reaction_url = f"{SOCIAL}/posts/{post_id}/reaction"
    assert author.post(comments_url, json={"body": "Un comentario"}, headers=author_headers).status_code == 201
    assert author.put(reaction_url, headers=author_headers).status_code == 200
    image = BytesIO()
    Image.new("RGB", (4, 4)).save(image, format="PNG")
    upload = author.post(
        f"{SOCIAL}/posts/{post_id}/media",
        files={"file": ("test.png", image.getvalue(), "image/png")},
        headers=author_headers,
    )
    assert upload.status_code == 201, upload.text
    media_url = upload.json()["url"]
    assert author.get(media_url).status_code == 200

    assert report(author, ORIGIN, post_id).status_code == 403
    assert report(outsider, outsider_headers, post_id).status_code == 404
    assert report(author, author_headers, post_id).status_code == 204
    assert report(author, author_headers, post_id).status_code == 204
    assert author.get(f"{MODERATION}/access").json() == {"can_review": False}
    assert reviewer.get(f"{MODERATION}/access").json() == {"can_review": True}
    assert author.get(f"{MODERATION}/queue").status_code == 403
    assert outsider.get(f"{MODERATION}/queue").json() == []

    queue = reviewer.get(f"{MODERATION}/queue")
    assert queue.headers["Cache-Control"] == "no-store"
    assert "Cookie" in queue.headers["Vary"]
    item, = queue.json()
    assert set(item) == {"id", "body", "reason", "note", "target_kind", "created_at", "image_urls"}
    assert item["body"] == "Una publicación"
    assert item["note"] == "Revisar esto"
    review_media_url, = item["image_urls"]
    assert author.get(review_media_url).status_code == 403
    assert outsider.get(review_media_url).status_code == 404
    assert reviewer.get(review_media_url.rsplit("/", 1)[0] + f"/{uuid4()}").status_code == 404
    preview = reviewer.get(review_media_url)
    assert preview.status_code == 200
    assert preview.headers["Cache-Control"] == "private, no-store"
    assert preview.content == author.get(media_url).content
    assert resolve(reviewer, ORIGIN, item["id"], "hide").status_code == 403
    assert resolve(author, author_headers, item["id"], "hide").status_code == 403
    assert resolve(outsider, outsider_headers, item["id"], "hide").status_code == 404
    assert resolve(reviewer, reviewer_headers, item["id"], "hide").status_code == 204
    assert resolve(reviewer, reviewer_headers, item["id"], "hide").status_code == 204
    assert resolve(reviewer, reviewer_headers, item["id"], "dismiss").status_code == 409

    assert reviewer.get(f"{MODERATION}/queue").json() == []
    assert reviewer.get(review_media_url).status_code == 404
    assert author.get(f"{SOCIAL}/feed").json()["items"] == []
    assert author.get(media_url).status_code == 404
    assert author.get(comments_url).status_code == 404
    assert author.post(comments_url, json={"body": "Otro comentario"}, headers=author_headers).status_code == 404
    assert author.put(reaction_url, headers=author_headers).status_code == 404
    assert report(author, author_headers, post_id).status_code == 404

    with Session(engine) as db:
        saved, = db.scalars(select(ContentReport)).all()
        assert saved.reporter_id == author_id
        assert saved.resolver_id == reviewer_id
        assert saved.decision == "hide"
        assert saved.resolution_note == "Revisado en la unidad"
        assert saved.resolved_at is not None


def test_dismiss_preserves_post_and_hiding_comment_updates_feed_count(scenario):
    (author, reviewer, outsider), (author_headers, reviewer_headers, outsider_headers), _, post_id, _, _ = scenario
    comments_url = f"{SOCIAL}/posts/{post_id}/comments"
    created = author.post(comments_url, json={"body": "Un comentario"}, headers=author_headers)
    assert created.status_code == 201
    comment_id = created.json()["id"]
    assert report(outsider, outsider_headers, comment_id, "comment").status_code == 404
    assert report(author, author_headers, post_id).status_code == 204
    assert report(author, author_headers, comment_id, "comment").status_code == 204
    items = {item["target_kind"]: item for item in reviewer.get(f"{MODERATION}/queue").json()}

    assert resolve(reviewer, reviewer_headers, items["post"]["id"], "dismiss").status_code == 204
    assert author.get(f"{SOCIAL}/feed").json()["items"][0]["comment_count"] == 1
    assert resolve(reviewer, reviewer_headers, items["comment"]["id"], "hide").status_code == 204
    assert author.get(f"{SOCIAL}/feed").json()["items"][0]["comment_count"] == 0
    assert author.get(comments_url).json()["items"] == []
    assert report(author, author_headers, comment_id, "comment").status_code == 404


def test_removed_target_can_be_dismissed_and_revoked_moderator_loses_access(scenario):
    (author, reviewer, _), (author_headers, reviewer_headers, _), engine, post_id, _, reviewer_id = scenario
    assert report(author, author_headers, post_id).status_code == 204
    item, = reviewer.get(f"{MODERATION}/queue").json()
    assert author.delete(f"{SOCIAL}/posts/{post_id}", headers=author_headers).status_code == 204
    assert reviewer.get(f"{MODERATION}/queue").json()[0]["body"] is None
    assert resolve(reviewer, reviewer_headers, item["id"], "hide").status_code == 409
    assert resolve(reviewer, reviewer_headers, item["id"], "dismiss").status_code == 204

    with Session(engine) as db:
        membership = db.scalar(select(UnitMembership).where(UnitMembership.account_id == reviewer_id))
        membership.status = MembershipStatus.REVOKED
        db.commit()
    assert reviewer.get(f"{MODERATION}/access").json() == {"can_review": False}
    assert reviewer.get(f"{MODERATION}/queue").status_code == 403
    assert resolve(reviewer, reviewer_headers, item["id"], "dismiss").status_code == 403


@pytest.mark.skipif(not os.getenv("IDENTITY_TEST_DATABASE_URL"), reason="Requires PostgreSQL row locks")
def test_concurrent_reports_and_conflicting_resolutions(scenario):
    (author, reviewer, _), (author_headers, reviewer_headers, _), engine, post_id, _, _ = scenario
    with ThreadPoolExecutor(2) as pool:
        requests = [pool.submit(report, author, author_headers, post_id) for _ in range(2)]
        assert [request.result().status_code for request in requests] == [204, 204]

        item, = reviewer.get(f"{MODERATION}/queue").json()
        requests = [
            pool.submit(resolve, reviewer, reviewer_headers, item["id"], decision)
            for decision in ("hide", "dismiss")
        ]
        assert sorted(request.result().status_code for request in requests) == [204, 409]

    with Session(engine) as db:
        saved, = db.scalars(select(ContentReport)).all()
        visible = bool(author.get(f"{SOCIAL}/feed").json()["items"])
        assert visible == (saved.decision == "dismiss")


def test_personal_reports_only_reach_explicit_personal_moderators(scenario, monkeypatch):
    from app.core.config import settings

    (reporter, reviewer, _), (reporter_headers, reviewer_headers, _), _, _, _, reviewer_id = scenario
    submitted = reporter.post(f"{SOCIAL}/posts", json={"body": "Personal", "audience": "friends"}, headers=reporter_headers)
    assert submitted.status_code == 201
    post_id = submitted.json()["id"]
    assert report(reporter, reporter_headers, post_id).status_code == 204
    assert reviewer.get(f"{MODERATION}/queue").json() == []
    monkeypatch.setattr(settings, "personal_moderator_accounts", {reviewer_id})
    item, = reviewer.get(f"{MODERATION}/queue").json()
    assert item["body"] == "Personal"
    assert resolve(reviewer, reviewer_headers, item["id"], "hide").status_code == 204
    assert reporter.get(f"{SOCIAL}/posts/{post_id}").status_code == 404
