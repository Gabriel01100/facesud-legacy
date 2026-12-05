import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.core.config import settings


def test_spiritual_migration_upgrade_and_downgrade(monkeypatch):
    database = os.getenv("IDENTITY_TEST_DATABASE_URL")
    if not database:
        pytest.skip("Requires an isolated PostgreSQL test database")

    schema = f"spiritual_migration_{uuid4().hex}"
    admin_engine = create_engine(database)
    with admin_engine.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(database)
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "migrations"))
    monkeypatch.setenv("PGOPTIONS", f"-csearch_path={schema}")
    monkeypatch.setattr(settings, "database_url", database)

    try:
        command.upgrade(config, "0023_spiritual_ecosystem")
        with engine.begin() as connection:
            assert connection.scalar(text("SELECT count(*) FROM spiritual_references")) == 11
            account_id, post_id = uuid4(), uuid4()
            connection.execute(text("""
                INSERT INTO identity_accounts (id, email_normalized, status)
                VALUES (:id, 'migration@example.com', 'active')
            """), {"id": account_id})
            connection.execute(text("""
                INSERT INTO social_posts (id, author_account_id, body, scripture_id)
                VALUES (:id, :account_id, '', 1)
            """), {"id": post_id, "account_id": account_id})

        command.downgrade(config, "0022_community_events")
        with engine.connect() as connection:
            assert not inspect(connection).has_table("spiritual_references")
            assert connection.scalar(text("SELECT body FROM social_posts WHERE id = :id"),
                                     {"id": post_id}) == "Salmos 23:1–4"

        command.upgrade(config, "0023_spiritual_ecosystem")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM spiritual_references")) == 11
            assert connection.scalar(text("SELECT scripture_id FROM social_posts WHERE id = :id"),
                                     {"id": post_id}) is None

        command.upgrade(config, "head")
        with engine.begin() as connection:
            assert inspect(connection).has_table("study_entries")
            assert connection.scalar(text("SELECT members_since > created_at FROM social_posts WHERE id = :id"),
                                     {"id": post_id}) is True
            assert connection.scalar(text("SELECT count(*) FROM reading_plans WHERE category = 'facesud'")) == 2
            assert connection.scalar(text("SELECT count(*) FROM reading_milestone_references")) == 7
            connection.execute(text("""
                INSERT INTO study_entries
                (id, account_id, kind, title, body, conclusion, created_at, updated_at, note_reference_id)
                VALUES (:id, :account, 'note', '', 'Nota', '', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1)
            """), {"id": uuid4(), "account": account_id})
        with engine.connect() as connection:
            assert inspect(connection).has_table("community_sectors")
            assert "sector_id" in {column["name"] for column in inspect(connection).get_columns("social_posts")}
        with engine.begin() as connection:
            connection.execute(text("UPDATE social_posts SET body = '', image_only = TRUE WHERE id = :id"), {"id": post_id})
        command.downgrade(config, "0026_community_accounts")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT body FROM social_posts WHERE id = :id"),
                                     {"id": post_id}) == "Publicación con imágenes"
        command.downgrade(config, "0025_reading_plans")
        with engine.connect() as connection:
            assert not inspect(connection).has_table("community_sectors")
            assert connection.scalar(text("SELECT count(*) FROM reading_plans")) == 2
        command.downgrade(config, "0024_personal_study")
        with engine.connect() as connection:
            assert not inspect(connection).has_table("reading_plans")
            assert connection.scalar(text("SELECT count(*) FROM study_entries")) == 1
        command.downgrade(config, "0023_spiritual_ecosystem")
        with engine.connect() as connection:
            assert not inspect(connection).has_table("study_entries")
            assert connection.scalar(text("SELECT count(*) FROM spiritual_references")) == 11
            assert connection.scalar(text("SELECT count(*) FROM social_posts")) == 1
    finally:
        engine.dispose()
        with admin_engine.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin_engine.dispose()
