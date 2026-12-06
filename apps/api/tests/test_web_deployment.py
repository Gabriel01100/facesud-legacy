from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.web import mount_web


def test_production_web_serves_entrypoints_and_preserves_api_routing(tmp_path):
    (tmp_path / "index.html").write_text("<title>nexud</title>")
    (tmp_path / "nexud-n.svg").write_text("<svg/>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log('nexud')")
    (tmp_path / "fonts").mkdir()
    (tmp_path / "fonts" / "font.woff2").write_bytes(b"font")

    app = FastAPI()

    @app.get("/api/v1/hello")
    def hello():
        return {"status": "ok"}

    mount_web(app, tmp_path)

    with TestClient(app) as client:
        for path in ("/", "/verify-email?token=verification", "/reset-password?token=recovery"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.text == "<title>nexud</title>"
            assert response.headers["Referrer-Policy"] == "no-referrer"

        assert client.head("/").status_code == 200
        assert client.get("/nexud-n.svg").headers["content-type"] == "image/svg+xml"
        assert client.get("/assets/app.js").status_code == 200
        assert client.get("/fonts/font.woff2").status_code == 200
        assert client.get("/api/v1/hello").json() == {"status": "ok"}
        assert client.get("/api/v1/unknown").json() == {"detail": "Not Found"}
        assert client.get("/assets/unknown").status_code == 404
