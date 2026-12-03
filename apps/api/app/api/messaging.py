from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, require_csrf
from app.core.database import get_db
from app.messaging.service import accept_request, list_requests, remove_request, request_contact
from app.models.identity import UserSession
from app.social.content import TargetKind
from app.social.service import SocialRuleError

router = APIRouter(prefix="/api/v1/messaging/requests", tags=["messaging"])


class CreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: TargetKind
    content_id: UUID


class RequestItem(BaseModel):
    id: UUID
    display_name: str | None
    username: str | None
    state: Literal["incoming", "outgoing", "accepted"]


class RequestPage(BaseModel):
    items: list[RequestItem]
    next_after: UUID | None


@router.get("", response_model=RequestPage)
def get_requests(
    after: UUID | None = None, limit: int = Query(default=25, ge=1, le=50),
    session: UserSession = Depends(get_current_session), db: Session = Depends(get_db),
) -> RequestPage:
    rows = list_requests(db, account_id=session.account_id, after=after, limit=limit + 1)
    items = [
        RequestItem(
            id=record.id, display_name=name, username=username,
            state="accepted" if record.accepted_at else "outgoing" if record.sender_id == session.account_id else "incoming",
        )
        for record, name, username in rows[:limit]
    ]
    return RequestPage(items=items, next_after=items[-1].id if len(rows) > limit else None)


@router.post("", status_code=204)
def send_request(
    data: CreateRequest, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> None:
    try:
        request_contact(db, sender_id=session.account_id, kind=data.kind, content_id=data.content_id)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Content not found.") from None


@router.put("/{request_id}/accept", status_code=204)
def accept(
    request_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> None:
    if not accept_request(db, account_id=session.account_id, request_id=request_id):
        raise HTTPException(status_code=404, detail="Request not found.")


@router.delete("/{request_id}", status_code=204)
def remove(
    request_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db),
) -> None:
    remove_request(db, account_id=session.account_id, request_id=request_id)
