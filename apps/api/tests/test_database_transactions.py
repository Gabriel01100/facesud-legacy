from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import database
from app.core.config import settings
from app.identity.sessions import create_session
from app.main import app, database_pool_busy
from app.models.base import Base
from app.models.identity import Account, AccountStatus
from app.models.post import Post


def test_publication_success_is_sent_only_after_commit(monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False},
    )
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(database, "SessionLocal", sessions)
    Base.metadata.create_all(engine)
    with sessions.begin() as db:
        account = Account(email_normalized="commit-test@example.net", status=AccountStatus.ACTIVE)
        db.add(account)
        db.flush()
        _, token, csrf = create_session(db, account_id=account.id, expires_at=datetime.now(UTC) + timedelta(hours=1))

    @event.listens_for(sessions, "after_flush")
    def record_post_write(db, _):
        if any(isinstance(row, Post) for row in db.new):
            db.info["test_post_write"] = True

    @event.listens_for(sessions, "before_commit")
    def fail_post_commit(db):
        if db.info.get("test_post_write"):
            raise RuntimeError("Simulated database commit failure")

    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.post(
                "/api/v1/social/posts",
                json={"body": "Publicación de prueba", "audience": "members"},
                headers={
                    "Origin": settings.allowed_origins[0],
                    "X-CSRF-Token": csrf,
                    "Cookie": f"{settings.session_cookie_name}={token}",
                },
            )
        assert response.status_code == 500
        with sessions() as db:
            assert db.scalar(select(func.count()).select_from(Post)) == 0
    finally:
        engine.dispose()


def test_database_admission_times_out_and_releases_slot(monkeypatch):
    monkeypatch.setattr(database, "database_url", make_url("postgresql+psycopg://localhost/test"))
    monkeypatch.setattr(settings, "database_pool_size", 1)
    monkeypatch.setattr(settings, "database_pool_max_overflow", 0)
    monkeypatch.setattr(settings, "database_pool_timeout_seconds", 1)
    admitted = Event()
    finish = Event()
    fixture_app = FastAPI(lifespan=database.database_lifespan)
    fixture_app.add_exception_handler(PoolTimeout, database_pool_busy)

    @fixture_app.get("/busy")
    def busy(db: Session = database.db_session):
        admitted.set()
        assert finish.wait(5)
        return {"ok": True}

    @fixture_app.get("/ready-to-serve")
    def ready_to_serve():
        return {"ok": True}

    with TestClient(fixture_app) as client, ThreadPoolExecutor(max_workers=2) as threads:
        first = threads.submit(client.get, "/busy")
        try:
            assert admitted.wait(3)
            second = threads.submit(client.get, "/busy")
            assert client.get("/ready-to-serve").status_code == 200
            rejected = second.result(timeout=3)
            assert rejected.status_code == 503
            assert rejected.headers["Retry-After"] == "2"
        finally:
            finish.set()
        assert first.result(timeout=3).status_code == 200
        assert client.get("/busy").status_code == 200
