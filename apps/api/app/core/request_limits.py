import re
from time import monotonic

from anyio import fail_after
from starlette.datastructures import Headers
from starlette.formparsers import MultiPartException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.media.videos import MAX_VIDEO_BYTES
from app.media.voice import MAX_VOICE_BYTES

_API_BODY_LIMIT = 256 * 1024
_STUDY_BODY_LIMIT = 3 * 1024 * 1024
_FORM_OVERHEAD = 64 * 1024
_UPLOAD_BODY_SECONDS = 45
_SINGLE_IMAGE = re.compile(r"/api/v1/(?:profile/me/avatar|social/posts/[^/]+/media)")
_VOICE_UPLOAD = re.compile(r"/api/v1/messaging/requests/[^/]+/messages/audio")
_POST_IMAGES = re.compile(r"/api/v1/social/posts/[^/]+")


def _image_count(method: str, path: str) -> int:
    if method == "POST":
        if _SINGLE_IMAGE.fullmatch(path):
            return 1
        if path in ("/api/v1/social/posts/with-images", "/api/v1/social/posts/with-media"):
            return settings.media_max_post_images
    if method == "PATCH" and _POST_IMAGES.fullmatch(path):
        return settings.media_max_post_images
    return 0


class RequestLimits:
    def __init__(self, app: ASGIApp):
        self.app = app
        self.active_uploads = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/v1/"):
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        images = _image_count(scope["method"], path)
        voice_upload = scope["method"] == "POST" and _VOICE_UPLOAD.fullmatch(path) is not None
        is_upload = bool(images) or voice_upload
        limit = _STUDY_BODY_LIMIT if path.startswith("/api/v1/spiritual/") else _API_BODY_LIMIT
        if images:
            limit = images * settings.media_max_upload_bytes + _FORM_OVERHEAD
            if path in ("/api/v1/social/posts/with-images", "/api/v1/social/posts/with-media") or scope["method"] == "PATCH":
                limit += MAX_VIDEO_BYTES
        if voice_upload:
            limit = MAX_VOICE_BYTES + _FORM_OVERHEAD
        too_large = JSONResponse(
            {"detail": "La solicitud supera el tamaño permitido."}, status_code=413,
            headers={"Cache-Control": "no-store"},
        )
        length = Headers(scope=scope).get("content-length")
        if length is not None and length.isascii() and length.isdecimal():
            digits = length.lstrip("0") or "0"
            if len(digits) > len(str(limit)) or int(digits) > limit:
                await too_large(scope, receive, send)
                return

        if is_upload and self.active_uploads >= settings.media_concurrent_uploads:
            response = JSONResponse(
                {"detail": "Hay varios archivos procesándose. Esperá unos segundos y reintentá."},
                status_code=503, headers={"Retry-After": "2", "Cache-Control": "no-store"},
            )
            await response(scope, receive, send)
            return

        seen = 0
        rejection = None
        body_complete = False
        upload_deadline = monotonic() + _UPLOAD_BODY_SECONDS

        async def receive_limited() -> Message:
            nonlocal seen, rejection, body_complete
            if is_upload and not body_complete:
                try:
                    with fail_after(max(0, upload_deadline - monotonic())):
                        message = await receive()
                except TimeoutError:
                    rejection = JSONResponse(
                        {"detail": "La carga tardó demasiado. Volvé a intentar."}, status_code=408,
                        headers={"Cache-Control": "no-store"},
                    )
                    raise MultiPartException("Upload deadline exceeded.") from None
            else:
                message = await receive()
            if message["type"] == "http.request":
                body_complete = not message.get("more_body", False)
                seen += len(message.get("body", b""))
                if seen > limit:
                    rejection = too_large
                    # Starlette closes the multipart spool files on this exception.
                    raise MultiPartException("Request body exceeds the configured limit.")
            return message

        async def send_limited(message: Message) -> None:
            if rejection is None:
                await send(message)
            elif message["type"] == "http.response.start":
                await rejection(scope, receive, send)

        if is_upload:
            self.active_uploads += 1
        try:
            await self.app(scope, receive_limited, send_limited)
        finally:
            if is_upload:
                self.active_uploads -= 1
