from uuid import UUID

from app.core.cache import redis_client

PRESENCE_TTL_SECONDS = 90


def _key(session_id: UUID) -> str:
    return f"facesud:presence:{session_id}"


def record_presence(session_id: UUID) -> None:
    redis_client.set(_key(session_id), "1", ex=PRESENCE_TTL_SECONDS)


def active_presence(session_ids: list[UUID]) -> set[UUID]:
    values = redis_client.mget([_key(session_id) for session_id in session_ids])
    return {session_id for session_id, value in zip(session_ids, values) if value is not None}
