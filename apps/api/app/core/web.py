from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def mount_web(app: FastAPI, dist: Path) -> None:
    index = dist / "index.html"
    logo = dist / "nexud-n.svg"
    if not index.is_file() or not logo.is_file():
        raise RuntimeError("The nexud web build is incomplete.")

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/invite", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/verify-email", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/reset-password", methods=["GET", "HEAD"], include_in_schema=False)
    def web_entrypoint() -> FileResponse:
        return FileResponse(index, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    @app.api_route("/nexud-n.svg", methods=["GET", "HEAD"], include_in_schema=False)
    def web_logo() -> FileResponse:
        return FileResponse(logo)

    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="web-assets")
    app.mount("/fonts", StaticFiles(directory=dist / "fonts"), name="web-fonts")
