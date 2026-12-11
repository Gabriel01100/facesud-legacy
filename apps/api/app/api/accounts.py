from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.auth import _clear_session_cookie
from app.api.dependencies.identity import get_current_session, identity_client_address, require_csrf_without_touch
from app.api.schemas.identity import InvitationSummary, IssuedInvitation
from app.core.config import settings
from app.core.database import get_db
from app.identity.account_management import erase_account, lock_account, suspend_account, validate_current_password
from app.identity.invitations import issue_invite, list_available_invites, revoke_invite
from app.identity.rate_limit import consume_password_change_attempt
from app.media.account_cleanup import purge_account_media
from app.media.storage import MediaStorage, get_media_storage
from app.models.account_management import AccountAdministrationAction
from app.models.identity import Account, AccountStatus, UserSession

router = APIRouter(prefix="/api/v1/auth", tags=["account management"])


class DeleteOwnAccount(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: SecretStr = Field(min_length=1, max_length=1024)


class AdminAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["suspend", "reactivate", "delete"]


class AccountItem(BaseModel):
    id: UUID
    email: str
    status: AccountStatus
    manageable: bool


def _is_admin(session: UserSession) -> bool:
    return session.account is not None and session.account.email_normalized in settings.account_admins


def _require_admin(session: UserSession):
    if not _is_admin(session):
        raise HTTPException(403, "Se requiere administración global.")


def _purge_after_delete(db: Session, storage: MediaStorage, keys: list[str]):
    db.commit()
    if keys:
        try:
            purge_account_media(db, storage, keys)
            db.commit()
        except SQLAlchemyError:
            # The durable cleanup rows remain available for an operational retry.
            db.rollback()


@router.delete("/me", status_code=204)
def delete_my_account(data: DeleteOwnAccount, request: Request, response: Response,
                      session: UserSession = Depends(require_csrf_without_touch), db: Session = Depends(get_db),
                      storage: MediaStorage = Depends(get_media_storage)):
    retry = consume_password_change_attempt(
        db, ip_address=identity_client_address(request), email=session.account.email_normalized,
    )
    db.commit()
    if retry is not None:
        raise HTTPException(429, "Demasiados intentos. Probá más tarde.", headers={"Retry-After": str(retry)})
    account = lock_account(db, session.account_id)
    if account is None or account.status != AccountStatus.ACTIVE:
        raise HTTPException(401, "La sesión ya no está disponible.")
    if not validate_current_password(db, account.id, data.current_password.get_secret_value()):
        raise HTTPException(400, "La contraseña actual es incorrecta.")
    _purge_after_delete(db, storage, erase_account(db, account))
    _clear_session_cookie(response)


@router.get("/admin/access")
def admin_access(session: UserSession = Depends(get_current_session)) -> dict[str, bool]:
    is_admin = _is_admin(session)
    return {"can_manage_accounts": is_admin, "can_manage_invites": is_admin and settings.registration_invite_only}


def _require_invite_admin(session: UserSession) -> None:
    _require_admin(session)
    if not settings.registration_invite_only:
        raise HTTPException(404, "Las invitaciones están deshabilitadas.")


@router.get("/admin/invitations", response_model=list[InvitationSummary])
def admin_invitations(session: UserSession = Depends(get_current_session), db: Session = Depends(get_db)):
    _require_invite_admin(session)
    return list_available_invites(db)


@router.post("/admin/invitations", response_model=IssuedInvitation, status_code=201)
def create_invitation(session: UserSession = Depends(require_csrf_without_touch), db: Session = Depends(get_db)):
    _require_invite_admin(session)
    invite, token = issue_invite(db, session.account_id)
    return IssuedInvitation(
        id=invite.id, created_at=invite.created_at, expires_at=invite.expires_at,
        url=f"{settings.frontend_base_url.rstrip('/')}/invite#{token}",
    )


@router.delete("/admin/invitations/{invite_id}", status_code=204)
def delete_invitation(
    invite_id: UUID, session: UserSession = Depends(require_csrf_without_touch), db: Session = Depends(get_db),
):
    _require_invite_admin(session)
    if not revoke_invite(db, invite_id):
        raise HTTPException(404, "La invitación ya no está disponible.")


@router.get("/admin/accounts", response_model=list[AccountItem])
def admin_accounts(q: str = Query("", max_length=320), offset: int = Query(0, ge=0, le=2_147_483_500),
                   limit: int = Query(25, ge=1, le=50), session: UserSession = Depends(get_current_session),
                   db: Session = Depends(get_db)):
    _require_admin(session)
    query = select(Account).order_by(Account.email_normalized, Account.id).offset(offset).limit(limit)
    if q.strip():
        query = query.where(Account.email_normalized.icontains(q.strip().replace("\x00", ""), autoescape=True))
    return [AccountItem(id=account.id, email=account.email_normalized, status=account.status,
                        manageable=account.email_normalized not in settings.account_admins)
            for account in db.scalars(query)]


@router.post("/admin/accounts/{account_id}/actions", status_code=204)
def admin_action(account_id: UUID, data: AdminAction,
                 session: UserSession = Depends(require_csrf_without_touch), db: Session = Depends(get_db),
                 storage: MediaStorage = Depends(get_media_storage)):
    _require_admin(session)
    # Check and lock the acting account and the target in one deterministic order.
    accounts = {account.id: account for account in db.scalars(select(Account).where(
        Account.id.in_([session.account_id, account_id]),
    ).order_by(Account.id).with_for_update().execution_options(populate_existing=True))}
    actor = accounts.get(session.account_id)
    if actor is None or actor.status != AccountStatus.ACTIVE or actor.email_normalized not in settings.account_admins:
        raise HTTPException(403, "Se requiere administración global.")
    target = accounts.get(account_id)
    if target is None:
        raise HTTPException(404, "Cuenta no disponible.")
    if target.email_normalized in settings.account_admins:
        raise HTTPException(403, "La cuenta tiene permisos de administración global.")
    if data.action == "suspend":
        if target.status == AccountStatus.SUSPENDED:
            return
        if target.status != AccountStatus.ACTIVE:
            raise HTTPException(409, "Solo se pueden suspender cuentas activas.")
        suspend_account(db, target)
    elif data.action == "reactivate":
        if target.status == AccountStatus.ACTIVE:
            return
        if target.status != AccountStatus.SUSPENDED:
            raise HTTPException(409, "Solo se pueden reactivar cuentas suspendidas.")
        target.status = AccountStatus.ACTIVE
    db.add(AccountAdministrationAction(actor_id=actor.id, target_id=target.id, action=data.action))
    if data.action == "delete":
        _purge_after_delete(db, storage, erase_account(db, target))
