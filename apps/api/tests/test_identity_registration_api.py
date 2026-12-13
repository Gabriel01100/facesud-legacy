import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import get_db
from app.identity.security import token_digest
from app.main import app
from app.models.base import Base
from app.models.identity import Account, AccountStatus, EmailVerificationToken, PasswordCredential, RegistrationInvite
from app.models.profile import UserProfile


def build_client(monkeypatch, *, admin_email=None):
    database_url = os.getenv("IDENTITY_TEST_DATABASE_URL")
    if database_url:
        engine = create_engine(database_url, pool_pre_ping=True)
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    else:
        engine = create_engine(
            "sqlite+pysqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)

    def override_get_db():
        with Session(engine, expire_on_commit=False) as db:
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    config = Settings(
        app_env="test",
        smtp_host="mailpit",
        email_from="nexud <noreply@nexud.local>",
        registration_invite_only=admin_email is not None,
        account_admin_emails=admin_email or "",
    )
    monkeypatch.setattr("app.api.auth.settings", config)
    monkeypatch.setattr("app.api.accounts.settings", config)
    sent = []

    def fake_send(recipient, token):
        sent.append((recipient, token))

    monkeypatch.setattr("app.api.auth.send_verification_email", fake_send)
    return TestClient(app), engine, sent


def teardown(client, engine):
    app.dependency_overrides.clear()
    client.close()
    engine.dispose()


def test_registration_creates_pending_account_and_sends_single_use_token(monkeypatch):
    client, engine, sent = build_client(monkeypatch)
    try:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "Person@Example.com", "birth_date": "1990-06-15", "password": "a-long-test-password",
                "username": " @Person_01 ", "display_name": "  Ana   Pérez  ",
            },
            headers={"Origin": "http://localhost:5173"},
        )
        assert response.status_code == 202
        assert sent and sent[0][0] == "person@example.com"
        with Session(engine) as db:
            account = db.scalar(select(Account))
            credential = db.scalar(select(PasswordCredential))
            token = db.scalar(select(EmailVerificationToken))
            assert account.status == AccountStatus.PENDING_EMAIL
            assert account.birth_date.isoformat() == "1990-06-15"
            profile = db.scalar(select(UserProfile))
            assert profile.username == "person_01"
            assert profile.display_name == "Ana Pérez"
            assert credential.password_hash != "a-long-test-password"
            assert token.token_hash == token_digest(sent[0][1])
            assert token.expires_at - token.created_at == timedelta(hours=24)
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "person@example.com", "password": "a-long-test-password"},
            headers={"Origin": "http://localhost:5173"},
        )
        assert login.status_code == 401
    finally:
        teardown(client, engine)



ORIGIN = {"Origin": "http://localhost:5173"}
AUTH_PATH = "/api/v1/auth"
INVITES_PATH = f"{AUTH_PATH}/admin/invitations"
ADMIN_EMAIL = "admin@example.com"
REGISTRATION = {"birth_date": "1990-06-15", "password": "a-long-test-password", "username": "person_01"}


@pytest.fixture
def pilot_client(monkeypatch):
    client, engine, sent = build_client(monkeypatch, admin_email=" , Admin@Example.com ,")
    try:
        uninvited = client.post(f"{AUTH_PATH}/register", json={**REGISTRATION, "email": "outside@example.com"}, headers=ORIGIN)
        owner = client.post(f"{AUTH_PATH}/register", json={**REGISTRATION, "email": ADMIN_EMAIL, "username": "pilot_admin"}, headers=ORIGIN)
        assert uninvited.status_code == owner.status_code == 202
        assert uninvited.json() == owner.json()
        assert [email for email, _ in sent] == [ADMIN_EMAIL]
        verify = client.post(f"{AUTH_PATH}/email-verification/verify", json={"token": sent[0][1]}, headers=ORIGIN)
        assert verify.status_code == 200
        login = client.post(
            f"{AUTH_PATH}/login", json={"email": ADMIN_EMAIL, "password": REGISTRATION["password"]}, headers=ORIGIN,
        )
        assert login.status_code == 200
        headers = {**ORIGIN, "X-CSRF-Token": login.json()["csrf_token"]}
        sent.clear()
        yield client, engine, sent, headers
    finally:
        teardown(client, engine)


def issue_pilot_invite(client, headers):
    response = client.post(INVITES_PATH, headers=headers)
    assert response.status_code == 201, response.text
    assert response.headers["Cache-Control"] == "no-store"
    invite = response.json()
    url = urlsplit(invite["url"])
    assert url.path == "/invite" and not url.query and url.fragment
    return invite, url.fragment


def test_admin_invitation_is_single_use_and_verification_is_still_required(pilot_client):
    admin, engine, sent, headers = pilot_client
    assert admin.post(INVITES_PATH, headers=ORIGIN).status_code == 403
    invite, token = issue_pilot_invite(admin, headers)
    rows = admin.get(INVITES_PATH).json()
    assert [row["id"] for row in rows] == [invite["id"]]
    assert "url" not in rows[0] and "token_hash" not in rows[0]
    email = "guest@example.net"

    with TestClient(app) as guest:
        assert guest.post(INVITES_PATH, headers=ORIGIN).status_code == 401
        payload = {**REGISTRATION, "email": email, "invitation_token": token}
        assert guest.post(f"{AUTH_PATH}/register", json=payload, headers=ORIGIN).status_code == 202
        replay = {**payload, "email": "replay@example.net"}
        assert guest.post(f"{AUTH_PATH}/register", json=replay, headers=ORIGIN).status_code == 400
        login = {"email": email, "password": REGISTRATION["password"]}
        assert guest.post(f"{AUTH_PATH}/login", json=login, headers=ORIGIN).status_code == 401
        assert [recipient for recipient, _ in sent] == [email]
        verified = guest.post(f"{AUTH_PATH}/email-verification/verify", json={"token": sent[0][1]}, headers=ORIGIN)
        assert verified.status_code == 200
        response = guest.post(f"{AUTH_PATH}/login", json=login, headers=ORIGIN)
        assert response.status_code == 200
        assert response.json()["username"] == "person_01"
        assert guest.get(f"{AUTH_PATH}/me").json()["username"] == "person_01"
        assert guest.post(INVITES_PATH, headers={**ORIGIN, "X-CSRF-Token": response.json()["csrf_token"]}).status_code == 403

    assert admin.get(INVITES_PATH).json() == []
    with Session(engine) as db:
        stored = db.scalar(select(RegistrationInvite))
        assert stored.used_at is not None and stored.token_hash == token_digest(token)
        assert set(db.scalars(select(Account.email_normalized))) == {ADMIN_EMAIL, email}


def test_username_is_required_and_a_collision_does_not_consume_the_invitation(pilot_client):
    admin, engine, sent, headers = pilot_client
    invite, token = issue_pilot_invite(admin, headers)
    payload = {**REGISTRATION, "email": "new-guest@example.net", "invitation_token": token}
    path = f"{AUTH_PATH}/register"
    missing = {key: value for key, value in payload.items() if key != "username"}
    assert admin.post(path, json=missing, headers=ORIGIN).status_code == 422
    assert admin.post(path, json={**payload, "username": "nombre inválido"}, headers=ORIGIN).status_code == 422

    duplicate = admin.post(path, json={**payload, "username": "@Pilot_Admin"}, headers=ORIGIN)
    assert duplicate.status_code == 409
    assert sent == []
    assert [row["id"] for row in admin.get(INVITES_PATH).json()] == [invite["id"]]
    with Session(engine) as db:
        assert list(db.scalars(select(Account.email_normalized))) == [ADMIN_EMAIL]

    created = admin.post(path, json={**payload, "username": "new_guest"}, headers=ORIGIN)
    assert created.status_code == 202
    assert [email for email, _ in sent] == [payload["email"]]
    pending = admin.post("/api/v1/profile/people/search", json={"term": "@new_guest"}, headers=headers)
    assert pending.status_code == 200
    assert pending.json()["items"] == []


def test_revoked_and_expired_invitations_cannot_be_used(pilot_client):
    admin, engine, sent, headers = pilot_client
    revoked, revoked_token = issue_pilot_invite(admin, headers)
    _, expired_token = issue_pilot_invite(admin, headers)
    assert admin.delete(f"{INVITES_PATH}/{revoked['id']}", headers=headers).status_code == 204
    with Session(engine) as db:
        expired = db.scalar(select(RegistrationInvite).where(RegistrationInvite.token_hash == token_digest(expired_token)))
        expired.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert admin.get(INVITES_PATH).json() == []
    for i, token in enumerate((revoked_token, expired_token, "a" * 43)):
        payload = {**REGISTRATION, "email": f"rejected-{i}@example.net", "invitation_token": token}
        assert admin.post(f"{AUTH_PATH}/register", json=payload, headers=ORIGIN).status_code == 400
    assert sent == []


def test_invitation_survives_existing_account_and_smtp_failure(pilot_client, monkeypatch):
    from app.identity.email import EmailDeliveryError

    admin, engine, sent, headers = pilot_client
    invite, token = issue_pilot_invite(admin, headers)
    payload = {**REGISTRATION, "invitation_token": token}
    path = f"{AUTH_PATH}/register"
    assert admin.post(path, json={**payload, "email": ADMIN_EMAIL}, headers=ORIGIN).status_code == 202

    def fail_delivery(recipient, verification_code):
        raise EmailDeliveryError("SMTP unavailable")

    guest = {**payload, "email": "retry@example.net"}
    with monkeypatch.context() as scoped:
        scoped.setattr("app.api.auth.send_verification_email", fail_delivery)
        assert admin.post(path, json=guest, headers=ORIGIN).status_code == 503

    assert [row["id"] for row in admin.get(INVITES_PATH).json()] == [invite["id"]]
    assert admin.post(path, json=guest, headers=ORIGIN).status_code == 202
    assert [recipient for recipient, _ in sent] == [guest["email"]]


def test_only_one_concurrent_registration_can_redeem_an_invitation(pilot_client):
    admin, engine, sent, headers = pilot_client
    if engine.dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL to exercise concurrent transactions")

    _, token = issue_pilot_invite(admin, headers)
    start = Barrier(2)

    def register(email):
        with TestClient(app) as guest:
            start.wait(timeout=10)
            payload = {**REGISTRATION, "email": email, "invitation_token": token}
            return guest.post(f"{AUTH_PATH}/register", json=payload, headers=ORIGIN).status_code

    emails = ("first-guest@example.net", "second-guest@example.net")
    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(register, emails)) == [202, 400]
    assert len(sent) == 1 and sent[0][0] in emails
    with Session(engine) as db:
        assert set(db.scalars(select(Account.email_normalized))) == {ADMIN_EMAIL, sent[0][0]}


def test_registration_rolls_back_pending_account_when_email_delivery_fails(monkeypatch):
    client, engine, _ = build_client(monkeypatch)

    def fail_delivery(recipient, token):
        from app.identity.email import EmailDeliveryError

        raise EmailDeliveryError("SMTP unavailable")

    monkeypatch.setattr("app.api.auth.send_verification_email", fail_delivery)
    try:
        response = client.post(
            "/api/v1/auth/register",
            json={"email": "person@example.com", "birth_date": "1990-06-15", "password": "a-long-test-password", "username": "person_01"},
            headers={"Origin": "http://localhost:5173"},
        )
        assert response.status_code == 503
        with Session(engine) as db:
            assert db.scalar(select(Account)) is None
            assert db.scalar(select(EmailVerificationToken)) is None
            assert db.scalar(select(UserProfile)) is None
    finally:
        teardown(client, engine)


def test_failed_resend_keeps_the_previous_verification_token_valid(monkeypatch):
    client, engine, sent = build_client(monkeypatch)
    try:
        headers = {"Origin": "http://localhost:5173"}
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": "person@example.com", "birth_date": "1990-06-15", "password": "a-long-test-password", "username": "person_01"},
            headers=headers,
        )
        assert registered.status_code == 202
        original_token = sent[0][1]

        def fail_delivery(recipient, token):
            from app.identity.email import EmailDeliveryError

            raise EmailDeliveryError("SMTP unavailable")

        monkeypatch.setattr("app.api.auth.send_verification_email", fail_delivery)
        resent = client.post(
            "/api/v1/auth/email-verification/resend",
            json={"email": "person@example.com"},
            headers=headers,
        )
        assert resent.status_code == 202

        still_valid = client.post(
            "/api/v1/auth/email-verification/verify",
            json={"token": original_token},
            headers=headers,
        )
        assert still_valid.status_code == 200
    finally:
        teardown(client, engine)

def test_email_verification_activates_account_and_token_cannot_be_reused(monkeypatch):
    client, engine, sent = build_client(monkeypatch)
    try:
        client.post(
            "/api/v1/auth/register",
            json={"email": "person@example.com", "birth_date": "1990-06-15", "password": "a-long-test-password", "username": "person_01"},
            headers={"Origin": "http://localhost:5173"},
        )
        token = sent[0][1]
        verified = client.post(
            "/api/v1/auth/email-verification/verify",
            json={"token": token},
            headers={"Origin": "http://localhost:5173"},
        )
        assert verified.status_code == 200
        with Session(engine) as db:
            assert db.scalar(select(Account)).status == AccountStatus.ACTIVE
        reused = client.post(
            "/api/v1/auth/email-verification/verify",
            json={"token": token},
            headers={"Origin": "http://localhost:5173"},
        )
        assert reused.status_code == 400
    finally:
        teardown(client, engine)


def test_expired_verification_token_is_rejected(monkeypatch):
    client, engine, sent = build_client(monkeypatch)
    try:
        client.post(
            "/api/v1/auth/register",
            json={"email": "person@example.com", "birth_date": "1990-06-15", "password": "a-long-test-password", "username": "person_01"},
            headers={"Origin": "http://localhost:5173"},
        )
        with Session(engine) as db:
            token_row = db.scalar(select(EmailVerificationToken))
            token_row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
        response = client.post(
            "/api/v1/auth/email-verification/verify",
            json={"token": sent[0][1]},
            headers={"Origin": "http://localhost:5173"},
        )
        assert response.status_code == 400
    finally:
        teardown(client, engine)


def test_resend_invalidates_previous_token(monkeypatch):
    client, engine, sent = build_client(monkeypatch)
    try:
        client.post(
            "/api/v1/auth/register",
            json={"email": "person@example.com", "birth_date": "1990-06-15", "password": "a-long-test-password", "username": "person_01"},
            headers={"Origin": "http://localhost:5173"},
        )
        client.post(
            "/api/v1/auth/email-verification/resend",
            json={"email": "person@example.com"},
            headers={"Origin": "http://localhost:5173"},
        )
        assert len(sent) == 2
        old_token = client.post(
            "/api/v1/auth/email-verification/verify",
            json={"token": sent[0][1]},
            headers={"Origin": "http://localhost:5173"},
        )
        assert old_token.status_code == 400
        new_token = client.post(
            "/api/v1/auth/email-verification/verify",
            json={"token": sent[1][1]},
            headers={"Origin": "http://localhost:5173"},
        )
        assert new_token.status_code == 200
    finally:
        teardown(client, engine)


def test_registration_rejects_untrusted_origin(monkeypatch):
    client, engine, _ = build_client(monkeypatch)
    try:
        response = client.post(
            "/api/v1/auth/register",
            json={"email": "person@example.com", "birth_date": "1990-06-15", "password": "a-long-test-password", "username": "person_01"},
            headers={"Origin": "https://attacker.example"},
        )
        assert response.status_code == 403
    finally:
        teardown(client, engine)


def test_registration_is_rate_limited_without_disclosing_account_state(monkeypatch):
    client, engine, _ = build_client(monkeypatch)
    try:
        headers = {"Origin": "http://localhost:5173"}
        payload = {"email": "person@example.com", "password": "a-long-test-password", "birth_date": "1990-06-15", "username": "person_01"}
        first = client.post("/api/v1/auth/register", json=payload, headers=headers)
        second = client.post("/api/v1/auth/register", json=payload, headers=headers)
        limited = client.post("/api/v1/auth/register", json=payload, headers=headers)

        assert first.status_code == 202
        assert second.status_code == 202
        assert first.json() == second.json()
        assert limited.status_code == 429
        assert int(limited.headers["Retry-After"]) > 0
    finally:
        teardown(client, engine)


def test_verification_resend_is_rate_limited(monkeypatch):
    client, engine, _ = build_client(monkeypatch)
    try:
        headers = {"Origin": "http://localhost:5173"}
        payload = {"email": "person@example.com"}
        responses = [
            client.post("/api/v1/auth/email-verification/resend", json=payload, headers=headers)
            for _ in range(4)
        ]

        assert [response.status_code for response in responses[:3]] == [202, 202, 202]
        assert responses[0].json() == responses[1].json() == responses[2].json()
        assert responses[3].status_code == 429
        assert int(responses[3].headers["Retry-After"]) > 0
    finally:
        teardown(client, engine)


def test_password_reset_is_generic_single_use_and_revokes_existing_sessions(monkeypatch):
    client, engine, verification_emails = build_client(monkeypatch)
    reset_emails = []
    monkeypatch.setattr("app.api.auth.send_password_reset_email", lambda recipient, token: reset_emails.append((recipient, token)))
    try:
        headers = {"Origin": "http://localhost:5173"}
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": "person@example.com", "birth_date": "1990-06-15", "password": "a-long-test-password", "username": "person_01"},
            headers=headers,
        )
        assert registered.status_code == 202
        verified = client.post(
            "/api/v1/auth/email-verification/verify",
            json={"token": verification_emails[0][1]},
            headers=headers,
        )
        assert verified.status_code == 200
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "person@example.com", "password": "a-long-test-password"},
            headers=headers,
        )
        assert login.status_code == 200

        request_reset = client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "person@example.com"},
            headers=headers,
        )
        unknown_reset = client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "missing@example.com"},
            headers=headers,
        )
        assert request_reset.status_code == unknown_reset.status_code == 202
        assert request_reset.json() == unknown_reset.json()
        assert len(reset_emails) == 1

        reset = client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": reset_emails[0][1], "new_password": "a-new-long-password"},
            headers=headers,
        )
        assert reset.status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 401

        old_login = client.post(
            "/api/v1/auth/login",
            json={"email": "person@example.com", "password": "a-long-test-password"},
            headers=headers,
        )
        new_login = client.post(
            "/api/v1/auth/login",
            json={"email": "person@example.com", "password": "a-new-long-password"},
            headers=headers,
        )
        assert old_login.status_code == 401
        assert new_login.status_code == 200

        reused = client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": reset_emails[0][1], "new_password": "another-new-password"},
            headers=headers,
        )
        assert reused.status_code == 400
    finally:
        teardown(client, engine)


def test_password_reset_requests_are_rate_limited(monkeypatch):
    client, engine, _ = build_client(monkeypatch)
    try:
        headers = {"Origin": "http://localhost:5173"}
        payload = {"email": "unknown@example.com"}
        responses = [
            client.post("/api/v1/auth/password-reset/request", json=payload, headers=headers)
            for _ in range(4)
        ]
        assert [response.status_code for response in responses[:3]] == [202, 202, 202]
        assert responses[0].json() == responses[1].json() == responses[2].json()
        assert responses[3].status_code == 429
        assert int(responses[3].headers["Retry-After"]) > 0
    finally:
        teardown(client, engine)


def test_registration_requires_declared_age_of_at_least_twelve(monkeypatch):
    from datetime import date

    monkeypatch.setattr("app.identity.age.age_policy_date", lambda: date(2026, 12, 3))
    client, engine, sent = build_client(monkeypatch)
    try:
        headers = {"Origin": "http://localhost:5173"}
        data = {"email": "person@example.com", "password": "a-long-test-password", "username": "person_01"}
        path = "/api/v1/auth/register"
        assert client.post(path, json=data, headers=headers).status_code == 422
        assert client.post(path, json={**data, "birth_date": "2014-12-04"}, headers=headers).status_code == 422
        assert client.post(path, json={**data, "birth_date": "2027-01-01"}, headers=headers).status_code == 422
        assert sent == []
        registered = client.post(path, json={**data, "birth_date": "2014-12-03"}, headers=headers)
        assert registered.status_code == 202
        assert len(sent) == 1
        assert "birth_date" not in registered.json()
    finally:
        teardown(client, engine)
