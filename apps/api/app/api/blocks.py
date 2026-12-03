from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.dependencies.identity import get_current_session, require_csrf
from app.core.database import get_db
from app.models.identity import UserSession
from app.safety.service import BlockOwnAccount, block_from_content, list_blocks, remove_block
from app.social.content import TargetKind
from app.social.service import SocialRuleError

router = APIRouter(prefix="/api/v1/safety/blocks", tags=["account safety"])


class BlockCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_kind: TargetKind
    target_id: UUID


class BlockItem(BaseModel):
    id: UUID
    display_name: str | None
    username: str | None


class BlockPage(BaseModel):
    items: list[BlockItem]
    next_after: UUID | None


@router.post("", status_code=204)
def create_block(
    data: BlockCreate, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)
) -> None:
    try:
        block_from_content(db, owner_id=session.account_id, kind=data.target_kind, target_id=data.target_id)
    except SocialRuleError:
        raise HTTPException(status_code=404, detail="Content not found.") from None
    except BlockOwnAccount:
        raise HTTPException(status_code=422, detail="You cannot block your own account.") from None


@router.get("", response_model=BlockPage)
def get_blocks(
    after: UUID | None = None, limit: int = Query(default=25, ge=1, le=50),
    session: UserSession = Depends(get_current_session), db: Session = Depends(get_db),
) -> BlockPage:
    rows = list_blocks(db, owner_id=session.account_id, after=after, limit=limit + 1)
    items = [BlockItem(id=block_id, display_name=name, username=username) for block_id, name, username in rows[:limit]]
    return BlockPage(items=items, next_after=items[-1].id if len(rows) > limit else None)


@router.delete("/{block_id}", status_code=204)
def delete_block(
    block_id: UUID, session: UserSession = Depends(require_csrf), db: Session = Depends(get_db)
) -> None:
    remove_block(db, owner_id=session.account_id, block_id=block_id)
