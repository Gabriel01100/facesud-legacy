import asyncio

from fastapi import FastAPI, File, UploadFile
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.request_limits import RequestLimits

PATH = "/api/v1/profile/me/avatar"


def build_app():
    app = FastAPI()
    app.add_middleware(RequestLimits)

    @app.post(PATH)
    def upload(file: UploadFile = File(...)):
        return {"size": len(file.file.read())}

    @app.post("/api/v1/example")
    def submit(data: dict):
        return data

    return app


def test_request_limits_count_streamed_bytes_and_release_upload_slot(monkeypatch):
    monkeypatch.setattr(settings, "media_max_upload_bytes", 1024)
    monkeypatch.setattr(settings, "media_concurrent_uploads", 1)

    async def check():
        async with AsyncClient(transport=ASGITransport(app=build_app()), base_url="http://test") as client:
            oversized = await client.post(PATH, content=b"x" * (70 * 1024))
            assert oversized.status_code == 413
            assert oversized.headers["cache-control"] == "no-store"

            async def multipart():
                yield b'--abc\r\nContent-Disposition: form-data; name="file"; filename="photo.png"\r\n\r\n'
                yield b"x" * 50_000
                yield b"x" * 30_000
                yield b"\r\n--abc--\r\n"

            response = await client.post(PATH, content=multipart(), headers={"Content-Type": "multipart/form-data; boundary=abc"})
            assert response.status_code == 413
            assert (await client.post(PATH, files={"file": ("a.png", b"abc")})).json() == {"size": 3}
            assert (await client.post("/api/v1/example", json={"body": "a" * 300_000})).status_code == 413

    asyncio.run(check())


def test_upload_saturation_leaves_regular_api_available(monkeypatch):
    monkeypatch.setattr(settings, "media_concurrent_uploads", 1)

    async def check():
        started = asyncio.Event()
        finish = asyncio.Event()

        async def upload():
            started.set()
            await finish.wait()
            yield b'--abc\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\n\r\nx\r\n--abc--\r\n'

        async with AsyncClient(transport=ASGITransport(app=build_app()), base_url="http://test") as client:
            task = asyncio.create_task(client.post(PATH, content=upload(), headers={
                "Content-Type": "multipart/form-data; boundary=abc",
            }))
            await started.wait()
            try:
                response = await client.post(PATH, files={"file": ("b.png", b"abc")})
                assert response.status_code == 503
                assert response.headers["retry-after"] == "2"
                assert (await client.post("/api/v1/example", json={"ok": True})).json() == {"ok": True}
            finally:
                finish.set()
                assert (await task).status_code == 200

    asyncio.run(check())


def test_stalled_upload_expires_and_releases_its_slot(monkeypatch):
    monkeypatch.setattr("app.core.request_limits._UPLOAD_BODY_SECONDS", 0.05)
    monkeypatch.setattr(settings, "media_concurrent_uploads", 1)

    async def check():
        async def stalled():
            await asyncio.sleep(1)
            yield b"unreachable"

        async with AsyncClient(transport=ASGITransport(app=build_app()), base_url="http://test") as client:
            response = await client.post(PATH, content=stalled(), headers={
                "Content-Type": "multipart/form-data; boundary=abc",
            })
            assert response.status_code == 408
            assert (await client.post(PATH, files={"file": ("a.png", b"abc")})).status_code == 200

    asyncio.run(check())
