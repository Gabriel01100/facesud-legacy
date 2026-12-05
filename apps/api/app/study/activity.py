from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.study import StudyActivity
from app.spiritual.catalog import local_day


def record_activity(db: Session, account_id: UUID, kind: str, target_id: UUID | int):
    instant = datetime.now(UTC)
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    db.execute(insert(StudyActivity).values(
        account_id=account_id, day=local_day(instant), kind=kind, target_id=str(target_id), occurred_at=instant,
    ).on_conflict_do_nothing(index_elements=["account_id", "day", "kind", "target_id"]))


def remove_activity(db: Session, account_id: UUID, target_id: UUID, *kinds: str):
    db.execute(delete(StudyActivity).where(
        StudyActivity.account_id == account_id, StudyActivity.target_id == str(target_id), StudyActivity.kind.in_(kinds),
    ))


def activity_for(account_id: UUID):
    return select(StudyActivity).where(
        StudyActivity.account_id == account_id,
    ).order_by(StudyActivity.day.desc(), StudyActivity.occurred_at.desc(), StudyActivity.kind, StudyActivity.target_id)
