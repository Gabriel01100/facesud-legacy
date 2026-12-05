from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.api.dependencies.identity import (
    get_current_session, get_passive_session, require_allowed_origin, require_csrf,
)
from app.core.database import get_db
from app.friends.presence import record_presence
from app.friends.service import (
    FriendshipRuleError, accept_request, list_connected_friends, list_connections, remove_connection, request_friendship,
)
from app.models.identity import UserSession
from app.social.content import TargetKind
from app.social.service import SocialRuleError

router = APIRouter(prefix="/api/v1/friends", tags=["friends"])


class FriendshipCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: TargetKind
    content_id: UUID


class Connection(BaseModel):
    id: UUID
    display_name: str | None
    username: str | None
    state: Literal["accepted", "incoming", "outgoing"]


class ConnectionPage(BaseModel):
    items: list[Connection]
    next_after: UUID | None


@router.get("", response_model=ConnectionPage)
def get_connections(
    after: UUID | None = None, limit: int = Query(default=25, ge=1, le=50),
    session: UserSession = Depends(get_current_session), db: Session = Depends(get_db),
) -> ConnectionPage:
    rows = list_connections(db, session.account_id, after, limit + 1)
    items = [
        Connection(
            id=record.id, display_name=name, username=username,
            state="accepted" if record.accepted_at else "outgoing" if record.requester_id == session.account_id else "incoming",
        )
        for record, name, username in rows[:limit]
    ]
    return ConnectionPage(items=items, next_after=items[-1].id if len(rows) > limit else None)


class ConnectedFriend(BaseModel):
    id: UUID
    display_name: str | None
    username: str | None


@router.put("/presence", status_code=204)
def report_presence(request: Request, session: UserSession = Depends(get_passive_session)) -> None:
    # PUT requires a browser CORS preflight. Check Origin again at the write
    # so presence never needs to rotate the shared session's CSRF token.
    require_allowed_origin(request)
    try:
        record_presence(session.id)
    except RedisError:
        raise HTTPException(503, "El estado de conexión no está disponible.") from None


@router.get("/online", response_model=list[ConnectedFriend])
def online_friends(
    limit: int = Query(default=6, ge=1, le=20), session: UserSession = Depends(get_passive_session),
    db: Session = Depends(get_db),
) -> list[ConnectedFriend]:
    try:
        return [ConnectedFriend(id=id_, display_name=name, username=username)
                for id_, name, username in list_connected_friends(db, session.account_id, limit)]
    except RedisError:
        raise HTTPException(503, "El estado de conexión no está disponible.") from None


@router.post("", status_code=204)
def add_request(
    data: FriendshipCreate, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> None:
    try:
        request_friendship(db, requester=session.account_id, kind=data.kind, content_id=data.content_id)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Content not found.") from None
    except FriendshipRuleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.put("/{friendship_id}/accept", status_code=204)
def accept(
    friendship_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> None:
    if not accept_request(db, account_id=session.account_id, friendship_id=friendship_id):
        raise HTTPException(status_code=404, detail="Request not found.")


@router.delete("/{friendship_id}", status_code=204)
def remove(
    friendship_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> None:
    remove_connection(db, account_id=session.account_id, friendship_id=friendship_id)
