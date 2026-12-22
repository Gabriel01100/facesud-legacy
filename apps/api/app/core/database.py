from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from anyio import CapacityLimiter, CancelScope, fail_after, to_thread
from fastapi import Depends, FastAPI, Request

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError, TimeoutError as PoolTimeout
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

database_url = make_url(settings.database_url)
pool_options = {}
if database_url.get_backend_name() == "postgresql":
    pool_options = {
        "pool_size": settings.database_pool_size,
        "max_overflow": settings.database_pool_max_overflow,
        "pool_timeout": settings.database_pool_timeout_seconds,
        "connect_args": {"connect_timeout": 5},
    }
engine = create_engine(database_url, pool_pre_ping=True, hide_parameters=True, **pool_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@asynccontextmanager
async def database_lifespan(app: FastAPI):
    slots = None
    if database_url.get_backend_name() == "postgresql":
        slots = CapacityLimiter(settings.database_pool_size + settings.database_pool_max_overflow)
    yield {"database_slots": slots}


async def get_db(request: Request) -> AsyncIterator[Session]:
    slots: CapacityLimiter | None = getattr(request.state, "database_slots", None)
    if slots is not None:
        try:
            # Queue before entering the thread pool so waiting requests cannot starve teardown.
            with fail_after(settings.database_pool_timeout_seconds):
                await slots.acquire()
        except TimeoutError as exc:
            raise PoolTimeout("Database request capacity reached.") from exc

    db = SessionLocal()
    try:
        yield db
        await to_thread.run_sync(db.commit)
    except BaseException:
        with CancelScope(shield=True):
            await to_thread.run_sync(db.rollback)
        raise
    finally:
        try:
            with CancelScope(shield=True):
                await to_thread.run_sync(db.close)
        finally:
            if slots is not None:
                slots.release()


# Finish the transaction before FastAPI sends the response.
db_session = Depends(get_db, scope="function")


def check_database() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
