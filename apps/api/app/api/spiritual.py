from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import Field
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, get_passive_session, require_csrf
from app.api.schemas.scripture import (
    CollectionDraft, CollectionItem, DailyItem, DailyVerse, PublicCollection, ScriptureBookItem, ScriptureItem,
    ScriptureSelection, Work,
)
from app.core.database import db_session
from app.models.identity import UserSession
from app.models.scripture import ScriptureCollection, ScriptureCollectionItem, ScriptureFavorite, ScriptureReference
from app.spiritual.books import BOOKS
from app.spiritual.catalog import PILOT_ZONE
from app.spiritual.daily_verses import EDITION, SOURCE_URL, daily_verse
from app.spiritual.service import (
    collection_references, collections_for, favorites, list_references, owned_collection,
    public_collections, reference_of_day, remove_reference, resolve_reference, save_reference,
)
from app.study.activity import record_activity, remove_activity

router = APIRouter(prefix="/api/v1/spiritual", tags=["spiritual"])


def _reference(db: Session, reference_id: int):
    reference = db.get(ScriptureReference, reference_id)
    if reference is None:
        raise HTTPException(404, "La referencia no está disponible.")
    return reference


def _collection(db: Session, account_id: UUID, collection_id: UUID, *, lock: bool = False):
    collection = owned_collection(db, account_id, collection_id, lock=lock)
    if collection is None:
        raise HTTPException(404, "La colección no está disponible.")
    return collection


@router.get("/daily", response_model=DailyItem)
def daily(_session: UserSession = Depends(get_passive_session), db: Session = db_session):
    day, reference = reference_of_day(db, datetime.now(UTC))
    if reference is None:
        raise HTTPException(503, "La escritura del día no está disponible.")
    verse = daily_verse(reference)
    return DailyItem(
        day=day, timezone=PILOT_ZONE.key, scripture=ScriptureItem.from_reference(reference),
        excerpt=DailyVerse(text=verse, edition=EDITION, source_url=SOURCE_URL) if verse else None,
    )


@router.get("/books", response_model=list[ScriptureBookItem])
def books(_session: UserSession = Depends(get_current_session)):
    return list(BOOKS.values())


@router.get("/references", response_model=list[ScriptureItem])
def references(
    work: Work | None = None,
    ids: list[Annotated[int, Field(ge=1, le=2_147_483_647)]] | None = Query(default=None, max_length=40),
    _session: UserSession = Depends(get_current_session), db: Session = db_session,
):
    return [ScriptureItem.from_reference(reference) for reference in list_references(db, work, ids)]


@router.post("/references", response_model=ScriptureItem)
def select_reference(data: ScriptureSelection, _session: UserSession = Depends(require_csrf), db: Session = db_session):
    book = BOOKS.get(data.book_code)
    if book is None or data.chapter > book.chapters:
        raise HTTPException(422, "Elegí un libro y un capítulo válidos.")
    if data.verse_end is not None and data.verse_end < data.verse_start:
        raise HTTPException(422, "El versículo final debe ser igual o posterior al inicial.")
    end = data.verse_end if data.verse_end != data.verse_start else None
    return ScriptureItem.from_reference(resolve_reference(db, book, data.chapter, data.verse_start, end))


@router.get("/favorites", response_model=list[ScriptureItem])
def get_favorites(session: UserSession = Depends(get_current_session), db: Session = db_session):
    return [ScriptureItem.from_reference(reference) for reference in favorites(db, session.account_id)]


@router.put("/favorites/{reference_id}", status_code=204)
def add_favorite(reference_id: int = Path(ge=1, le=2_147_483_647), session: UserSession = Depends(require_csrf),
                 db: Session = db_session):
    _reference(db, reference_id)
    if save_reference(db, ScriptureFavorite, account_id=session.account_id, reference_id=reference_id):
        record_activity(db, session.account_id, "favorite_saved", reference_id)


@router.delete("/favorites/{reference_id}", status_code=204)
def delete_favorite(reference_id: int = Path(ge=1, le=2_147_483_647), session: UserSession = Depends(require_csrf),
                    db: Session = db_session):
    remove_reference(db, ScriptureFavorite, account_id=session.account_id, reference_id=reference_id)


@router.get("/collections", response_model=list[CollectionItem])
def get_collections(session: UserSession = Depends(get_current_session), db: Session = db_session):
    return list(collections_for(db, session.account_id))


@router.post("/collections", response_model=CollectionItem, status_code=201)
def create_collection(data: CollectionDraft, session: UserSession = Depends(require_csrf),
                      db: Session = db_session):
    collection = ScriptureCollection(account_id=session.account_id, **data.model_dump())
    db.add(collection)
    db.flush()
    record_activity(db, session.account_id, "collection_updated", collection.id)
    return collection


@router.put("/collections/{collection_id}", response_model=CollectionItem)
def update_collection(collection_id: UUID, data: CollectionDraft, session: UserSession = Depends(require_csrf),
                      db: Session = db_session):
    collection = _collection(db, session.account_id, collection_id, lock=True)
    collection.name = data.name
    collection.description = data.description
    if "visibility" in data.model_fields_set:
        collection.visibility = data.visibility
    db.flush()
    record_activity(db, session.account_id, "collection_updated", collection.id)
    return collection


@router.delete("/collections/{collection_id}", status_code=204)
def delete_collection(collection_id: UUID, session: UserSession = Depends(require_csrf), db: Session = db_session):
    collection = _collection(db, session.account_id, collection_id, lock=True)
    remove_activity(db, session.account_id, collection.id, "collection_opened", "collection_updated")
    db.delete(collection)


@router.get("/collections/{collection_id}/references", response_model=list[ScriptureItem])
def get_collection_references(collection_id: UUID, session: UserSession = Depends(get_current_session),
                              db: Session = db_session):
    _collection(db, session.account_id, collection_id)
    return [ScriptureItem.from_reference(reference) for reference in collection_references(db, collection_id)]


@router.put("/collections/{collection_id}/references/{reference_id}", status_code=204)
def add_collection_reference(collection_id: UUID, reference_id: int = Path(ge=1, le=2_147_483_647),
                             session: UserSession = Depends(require_csrf), db: Session = db_session):
    _collection(db, session.account_id, collection_id, lock=True)
    _reference(db, reference_id)
    if save_reference(db, ScriptureCollectionItem, collection_id=collection_id, reference_id=reference_id):
        record_activity(db, session.account_id, "collection_updated", collection_id)


@router.delete("/collections/{collection_id}/references/{reference_id}", status_code=204)
def delete_collection_reference(collection_id: UUID, reference_id: int = Path(ge=1, le=2_147_483_647),
                                session: UserSession = Depends(require_csrf), db: Session = db_session):
    _collection(db, session.account_id, collection_id, lock=True)
    if remove_reference(db, ScriptureCollectionItem, collection_id=collection_id, reference_id=reference_id):
        record_activity(db, session.account_id, "collection_updated", collection_id)

@router.get("/public-collections", response_model=list[CollectionItem])
def list_public_collections(
    offset: int = Query(0, ge=0, le=2_147_483_500), limit: int = Query(25, ge=1, le=50),
    session: UserSession = Depends(get_current_session), db: Session = db_session,
):
    query = public_collections(session.account_id).order_by(ScriptureCollection.name, ScriptureCollection.id)
    return list(db.scalars(query.offset(offset).limit(limit)))


@router.get("/public-collections/{collection_id}", response_model=PublicCollection)
def get_public_collection(
    collection_id: UUID, session: UserSession = Depends(get_current_session), db: Session = db_session,
):
    collection = db.scalar(public_collections(session.account_id).where(
        ScriptureCollection.id == collection_id,
    ).with_for_update(of=ScriptureCollection, read=True))
    if collection is None:
        raise HTTPException(404, "La colección no está disponible.")
    refs = [ScriptureItem.from_reference(reference) for reference in collection_references(db, collection_id)]
    return PublicCollection(**CollectionItem.model_validate(collection).model_dump(), references=refs)
