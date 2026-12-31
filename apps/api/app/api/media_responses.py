import re

from fastapi import Request, Response
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from app.media.storage import MediaStorage
from app.models.media import MediaAsset

_BYTE_RANGE = re.compile(r"bytes=([0-9]{0,12})-([0-9]{0,12})", re.ASCII)
_CHUNK_SIZE = 64 * 1024


def _range(value: str, size: int) -> tuple[int, int] | None:
    match = _BYTE_RANGE.fullmatch(value)
    if not match:
        return None
    first, last = match.groups()
    if not first:
        count = int(last or 0)
        return (max(0, size - count), size - 1) if count else None
    start = int(first)
    end = min(int(last), size - 1) if last else size - 1
    return (start, end) if start <= end else None


def serve_media(request: Request, storage: MediaStorage, asset: MediaAsset) -> Response:
    is_video = asset.purpose == "post_video"
    extension = "mp4" if is_video else "webp"
    headers = {
        "Cache-Control": "private, no-store",
        "Vary": "Cookie",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'inline; filename="{asset.id}.{extension}"',
    }
    if not is_video:
        return Response(content=storage.get(asset.storage_key), media_type="image/webp", headers=headers)

    headers["Accept-Ranges"] = "bytes"
    size = asset.byte_size
    if request.method == "HEAD":
        return Response(headers={**headers, "Content-Length": str(size)}, media_type="video/mp4")
    requested = request.headers.get("range")
    partial = requested is not None and "if-range" not in request.headers
    if partial:
        span = _range(requested, size)
        if span is None:
            return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
        start, end = span
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    else:
        start, end = 0, size - 1

    length = end - start + 1
    headers["Content-Length"] = str(length)
    body = storage.open_video(asset.storage_key, start, end)

    def chunks():
        remaining = length
        with body:
            while remaining:
                chunk = body.read(min(remaining, _CHUNK_SIZE))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(chunks(), status_code=206 if partial else 200, media_type="video/mp4",
                             headers=headers, background=BackgroundTask(body.close))
