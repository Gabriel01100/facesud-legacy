from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.accounts import router as accounts_router
from app.api.blocks import router as blocks_router
from app.api.community import router as community_router
from app.api.events import router as events_router
from app.api.friends import router as friends_router
from app.api.health import router as health_router
from app.api.media import router as media_router
from app.api.messaging import router as messaging_router
from app.api.moderation import router as moderation_router
from app.api.notifications import router as notifications_router
from app.api.posts import router as posts_router
from app.api.interactions import router as interactions_router
from app.api.profiles import router as profiles_router
from app.api.spiritual import router as spiritual_router
from app.api.study import router as study_router
from app.api.sector_classes import router as sector_classes_router
from app.api.reading import router as reading_router
from app.core.config import settings
from app.core.database import database_lifespan
from app.core.request_limits import RequestLimits
from app.core.web import mount_web
from app.models import comment as comment_models, community as community_models, media as media_models, post as post_models, profile_avatar as profile_avatar_models, reaction as reaction_models  # noqa: F401 — register domain tables

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=database_lifespan)


@app.exception_handler(PoolTimeout)
async def database_pool_busy(request: Request, exc: PoolTimeout) -> JSONResponse:
    return JSONResponse(
        {"detail": "El servicio está ocupado. Esperá unos segundos y reintentá."},
        status_code=503, headers={"Retry-After": "2", "Cache-Control": "no-store"},
    )


@app.middleware("http")
async def prevent_private_response_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith((
        "/api/v1/admin/", "/api/v1/auth/", "/api/v1/profile/", "/api/v1/community/", "/api/v1/social/", "/api/v1/moderation/", "/api/v1/safety/", "/api/v1/notifications", "/api/v1/friends", "/api/v1/messaging/", "/api/v1/spiritual/"
    )):
        if not response.headers.get("Cache-Control"):
            response.headers["Cache-Control"] = "no-store"
    if request.url.path.startswith((
        "/api/v1/admin/", "/api/v1/auth/admin/", "/api/v1/profile/", "/api/v1/community/", "/api/v1/social/", "/api/v1/moderation/", "/api/v1/safety/", "/api/v1/notifications", "/api/v1/friends", "/api/v1/messaging/", "/api/v1/spiritual/"
    )):
        vary = response.headers.get("Vary")
        response.headers["Vary"] = f"{vary}, Cookie" if vary and "cookie" not in vary.lower() else (vary or "Cookie")
    return response


app.add_middleware(RequestLimits)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
app.include_router(health_router)
app.include_router(admin_router)
app.include_router(auth_router)
app.include_router(accounts_router)
app.include_router(profiles_router)
app.include_router(community_router)
app.include_router(sector_classes_router)
app.include_router(events_router)
app.include_router(posts_router)
app.include_router(media_router)
app.include_router(interactions_router)
app.include_router(moderation_router)
app.include_router(blocks_router)
app.include_router(notifications_router)
app.include_router(friends_router)
app.include_router(messaging_router)
app.include_router(spiritual_router)
app.include_router(study_router)
app.include_router(reading_router)

if settings.web_dist_path:
    mount_web(app, Path(settings.web_dist_path))
