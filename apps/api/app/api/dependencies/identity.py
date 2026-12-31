from ipaddress import ip_address

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import db_session
from app.identity.sessions import get_active_session, touch_session, verify_csrf_token
from app.models.identity import UserSession


def _active_session(request: Request, db: Session, *, touch: bool) -> UserSession:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    session = get_active_session(db, raw_token, touch=touch)
    if session is None:
        # Persist inactivity revocation before returning the authentication error.
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return session


def get_current_session(request: Request, db: Session = db_session) -> UserSession:
    return _active_session(request, db, touch=request.method == "GET")


def get_refreshable_session(request: Request, passive: bool = False, db: Session = db_session) -> UserSession:
    return _active_session(request, db, touch=request.method == "GET" and not passive)


def get_passive_session(request: Request, db: Session = db_session) -> UserSession:
    return _active_session(request, db, touch=False)


def identity_client_address(request: Request) -> str:
    if settings.trust_render_edge_client_ip:
        # Render's public edge replaces this header with the connecting IP.
        edge_address = request.headers.get("cf-connecting-ip")
        if edge_address:
            try:
                return str(ip_address(edge_address))
            except ValueError:
                pass
    return request.client.host if request.client else "unknown"


def require_allowed_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin not in settings.allowed_origins:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed")


def require_csrf_without_touch(
    request: Request, session: UserSession = Depends(get_passive_session),
) -> UserSession:
    require_allowed_origin(request)
    csrf_header = request.headers.get("x-csrf-token")
    if not csrf_header or not verify_csrf_token(session, csrf_header):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")
    return session


def require_csrf(
    session: UserSession = Depends(require_csrf_without_touch),
    db: Session = db_session,
) -> UserSession:
    touch_session(db, session)
    return session
