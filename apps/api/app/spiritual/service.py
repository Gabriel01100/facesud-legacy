from datetime import date, datetime
from uuid import UUID

from sqlalchemy import delete, func, literal_column, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models.identity import Account, AccountStatus
from app.models.scripture import (
    DailyScripture, ScriptureCollection, ScriptureCollectionItem, ScriptureFavorite, ScriptureReference,
)
from app.safety.policy import accounts_can_interact
from app.spiritual.books import ScriptureBook
from app.spiritual.catalog import DAILY_ROTATION, OFFICIAL_SOURCE, local_day


def reference_of_day(db: Session, instant: datetime):
    day = local_day(instant)
    scheduled = db.get(DailyScripture, day)
    key = scheduled.reference_id if scheduled else DAILY_ROTATION[day.toordinal() % len(DAILY_ROTATION)]
    return day, db.get(ScriptureReference, key)


def set_daily_reference(db: Session, day: date, reference_id: int) -> None:
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    db.execute(insert(DailyScripture).values(day=day, reference_id=reference_id).on_conflict_do_update(
        index_elements=[DailyScripture.day], set_={"reference_id": reference_id},
    ))


def list_references(db: Session, work, ids: list[int] | None = None):
    query = select(ScriptureReference).order_by(ScriptureReference.id)
    if work is not None:
        query = query.where(ScriptureReference.work == work)
    if ids is None:
        query = query.where(ScriptureReference.suggested.is_(True))
    else:
        query = query.where(ScriptureReference.id.in_(ids))
    return db.scalars(query)


def resolve_reference(db: Session, book: ScriptureBook, chapter: int, start: int, end: int | None):
    path = f"{book.code}/{chapter}"
    last_verse = func.coalesce(ScriptureReference.verse_end, literal_column("0"))
    existing = select(ScriptureReference).where(
        ScriptureReference.path == path, ScriptureReference.language == "spa",
        ScriptureReference.verse_start == start, last_verse == (end or 0),
    )
    reference = db.scalar(existing)
    if reference is not None:
        return reference

    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    data = {
        "work": book.work, "book": book.name, "chapter": chapter, "path": path,
        "verse_start": start, "verse_end": end, "source": OFFICIAL_SOURCE, "language": "spa", "suggested": False,
    }
    db.execute(insert(ScriptureReference).values(**data).on_conflict_do_nothing(
        index_elements=[ScriptureReference.path, ScriptureReference.language, ScriptureReference.verse_start, last_verse],
    ))
    return db.scalars(existing).one()


def list_saved(db: Session, model, owner_field, owner_id: UUID):
    return db.scalars(
        select(ScriptureReference).join(model, model.reference_id == ScriptureReference.id)
        .where(owner_field == owner_id).order_by(ScriptureReference.id)
    )


def save_reference(db: Session, model, **keys):
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    return db.scalar(insert(model).values(**keys).on_conflict_do_nothing(
        index_elements=list(keys),
    ).returning(model.reference_id)) is not None


def remove_reference(db: Session, model, **keys):
    return db.scalar(delete(model).filter_by(**keys).returning(model.reference_id)) is not None


def collections_for(db: Session, account_id: UUID):
    return db.scalars(select(ScriptureCollection).where(ScriptureCollection.account_id == account_id)
                      .order_by(ScriptureCollection.name, ScriptureCollection.id))


def owned_collection(db: Session, account_id: UUID, collection_id: UUID, *, lock: bool = False):
    query = select(ScriptureCollection).where(
        ScriptureCollection.id == collection_id, ScriptureCollection.account_id == account_id,
    )
    return db.scalar(query.with_for_update() if lock else query)


def favorites(db: Session, account_id: UUID):
    return list_saved(db, ScriptureFavorite, ScriptureFavorite.account_id, account_id)


def collection_references(db: Session, collection_id: UUID):
    return list_saved(db, ScriptureCollectionItem, ScriptureCollectionItem.collection_id, collection_id)

def public_collections(viewer_id: UUID):
    return select(ScriptureCollection).join(Account, Account.id == ScriptureCollection.account_id).where(
        ScriptureCollection.visibility == "public", Account.status == AccountStatus.ACTIVE,
        accounts_can_interact(viewer_id, Account.id),
    )
