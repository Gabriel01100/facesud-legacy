import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.media.storage import MediaStorage, MediaStorageError, get_media_storage
from app.models.account_management import AccountMediaDeletion

logger = logging.getLogger(__name__)


def queue_media_deletions(db: Session, keys: list[str]) -> None:
    db.add_all(AccountMediaDeletion(storage_key=key) for key in keys)


def purge_account_media(db: Session, storage: MediaStorage, keys: list[str] | None = None) -> int:
    query = select(AccountMediaDeletion).order_by(AccountMediaDeletion.created_at, AccountMediaDeletion.storage_key)
    if keys is not None:
        if not keys:
            return 0
        query = query.where(AccountMediaDeletion.storage_key.in_(keys))
    rows = db.scalars(query.limit(100).with_for_update(skip_locked=True)).all()
    removed = 0
    for row in rows:
        try:
            storage.delete(row.storage_key)
        except MediaStorageError:
            logger.warning("Private media deletion deferred for retry.")
        else:
            db.delete(row)
            removed += 1
    return removed


def main():
    with SessionLocal.begin() as db:
        removed = purge_account_media(db, get_media_storage())
    print(f"Private media objects removed: {removed}")


if __name__ == "__main__":
    main()


def purge_after_media_deletion(db: Session, storage: MediaStorage, keys: list[str]) -> None:
    db.commit()
    if keys:
        try:
            purge_account_media(db, storage, keys)
            db.commit()
        except SQLAlchemyError:
            # The durable cleanup rows remain available for an operational retry.
            db.rollback()
