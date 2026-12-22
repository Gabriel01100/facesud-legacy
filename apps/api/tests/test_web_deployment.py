from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.api.dependencies.identity import identity_client_address
from app.core.config import settings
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
        for path in ("/", "/invite", "/verify-email?token=verification", "/reset-password?token=recovery"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.text == "<title>nexud</title>"
            assert response.headers["Referrer-Policy"] == "no-referrer"
            assert response.headers["X-Frame-Options"] == "DENY"
            assert response.headers["X-Content-Type-Options"] == "nosniff"
            assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]

        assert client.head("/").status_code == 200
        assert client.get("/nexud-n.svg").headers["content-type"] == "image/svg+xml"
        assert client.get("/assets/app.js").status_code == 200
        assert client.get("/fonts/font.woff2").status_code == 200
        assert client.get("/api/v1/hello").json() == {"status": "ok"}
        assert client.get("/api/v1/unknown").json() == {"detail": "Not Found"}
        assert client.get("/assets/unknown").status_code == 404


def test_identity_uses_render_edge_ip_only_when_configured(monkeypatch):
    def request(edge_ip):
        return Request({
            "type": "http",
            "client": ("192.0.2.1", 80),
            "headers": [(b"cf-connecting-ip", edge_ip), (b"x-forwarded-for", b"198.51.100.25")],
        })

    monkeypatch.setattr(settings, "trust_render_edge_client_ip", False)
    assert identity_client_address(request(b"203.0.113.100")) == "192.0.2.1"

    monkeypatch.setattr(settings, "trust_render_edge_client_ip", True)
    assert identity_client_address(request(b"203.0.113.100")) == "203.0.113.100"
    assert identity_client_address(request(b"invalid")) == "192.0.2.1"
