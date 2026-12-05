from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, get_passive_session, require_csrf
from app.api.schemas.scripture import CollectionDraft, CollectionItem, DailyItem, ScriptureItem, Work
from app.core.database import get_db
from app.models.identity import UserSession
from app.models.scripture import ScriptureCollection, ScriptureCollectionItem, ScriptureFavorite, ScriptureReference
from app.spiritual.catalog import PILOT_ZONE
from app.spiritual.service import (
    collection_references, collections_for, favorites, list_references, owned_collection,
    reference_of_day, remove_reference, save_reference,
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
def daily(_session: UserSession = Depends(get_passive_session), db: Session = Depends(get_db)):
    day, reference = reference_of_day(db, datetime.now(UTC))
    if reference is None:
        raise HTTPException(503, "La escritura del día no está disponible.")
    return DailyItem(day=day, timezone=PILOT_ZONE.key, scripture=ScriptureItem.from_reference(reference))


@router.get("/references", response_model=list[ScriptureItem])
def references(work: Work | None = None, _session: UserSession = Depends(get_current_session),
               db: Session = Depends(get_db)):
    return [ScriptureItem.from_reference(reference) for reference in list_references(db, work)]


@router.get("/favorites", response_model=list[ScriptureItem])
def get_favorites(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    return [ScriptureItem.from_reference(reference) for reference in favorites(db, session.account_id)]


@router.put("/favorites/{reference_id}", status_code=204)
def add_favorite(reference_id: int = Path(ge=1, le=2_147_483_647), session: UserSession = Depends(require_csrf),
                 db: Session = Depends(get_db)):
    _reference(db, reference_id)
    if save_reference(db, ScriptureFavorite, account_id=session.account_id, reference_id=reference_id):
        record_activity(db, session.account_id, "favorite_saved", reference_id)


@router.delete("/favorites/{reference_id}", status_code=204)
def delete_favorite(reference_id: int = Path(ge=1, le=2_147_483_647), session: UserSession = Depends(require_csrf),
                    db: Session = Depends(get_db)):
    remove_reference(db, ScriptureFavorite, account_id=session.account_id, reference_id=reference_id)


@router.get("/collections", response_model=list[CollectionItem])
def get_collections(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    return list(collections_for(db, session.account_id))


@router.post("/collections", response_model=CollectionItem, status_code=201)
def create_collection(data: CollectionDraft, session: UserSession = Depends(require_csrf),
                      db: Session = Depends(get_db)):
    collection = ScriptureCollection(account_id=session.account_id, **data.model_dump())
    db.add(collection)
    db.flush()
    record_activity(db, session.account_id, "collection_updated", collection.id)
    return collection


@router.put("/collections/{collection_id}", response_model=CollectionItem)
def update_collection(collection_id: UUID, data: CollectionDraft, session: UserSession = Depends(require_csrf),
                      db: Session = Depends(get_db)):
    collection = _collection(db, session.account_id, collection_id, lock=True)
    collection.name = data.name
    collection.description = data.description
    db.flush()
    record_activity(db, session.account_id, "collection_updated", collection.id)
    return collection


@router.delete("/collections/{collection_id}", status_code=204)
def delete_collection(collection_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    collection = _collection(db, session.account_id, collection_id, lock=True)
    remove_activity(db, session.account_id, collection.id, "collection_opened", "collection_updated")
    db.delete(collection)


@router.get("/collections/{collection_id}/references", response_model=list[ScriptureItem])
def get_collection_references(collection_id: UUID, session: UserSession = Depends(get_current_session),
                              db: Session = Depends(get_db)):
    _collection(db, session.account_id, collection_id)
    return [ScriptureItem.from_reference(reference) for reference in collection_references(db, collection_id)]


@router.put("/collections/{collection_id}/references/{reference_id}", status_code=204)
def add_collection_reference(collection_id: UUID, reference_id: int = Path(ge=1, le=2_147_483_647),
                             session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    _collection(db, session.account_id, collection_id, lock=True)
    _reference(db, reference_id)
    if save_reference(db, ScriptureCollectionItem, collection_id=collection_id, reference_id=reference_id):
        record_activity(db, session.account_id, "collection_updated", collection_id)


@router.delete("/collections/{collection_id}/references/{reference_id}", status_code=204)
def delete_collection_reference(collection_id: UUID, reference_id: int = Path(ge=1, le=2_147_483_647),
                                session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)):
    _collection(db, session.account_id, collection_id, lock=True)
    if remove_reference(db, ScriptureCollectionItem, collection_id=collection_id, reference_id=reference_id):
        record_activity(db, session.account_id, "collection_updated", collection_id)
