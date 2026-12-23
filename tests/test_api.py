from io import BytesIO

from fastapi.testclient import TestClient
import numpy as np
from PIL import Image

from mirage import api
from mirage.config import Settings

client = TestClient(api.app)


def _png_bytes() -> bytes:
    buffer = BytesIO()
    Image.fromarray(np.arange(16, dtype=np.uint8).reshape(4, 4)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_health_endpoint() -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers["cache-control"] == "no-store"


def test_capabilities_disclose_research_scope() -> None:
    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    assert response.json()["clinical_diagnosis"] is False
    assert response.json()["source_files_persisted"] is False


def test_analyze_png_upload() -> None:
    response = client.post(
        "/api/v1/analyze",
        files={"file": ("synthetic.png", _png_bytes(), "image/png")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["format"] == "PNG"
    assert body["source_file_persisted"] is False
    assert body["features"]["shape"] == [4, 4]
    assert "synthetic.png" not in response.text


def test_rejects_unknown_format() -> None:
    response = client.post(
        "/api/v1/analyze",
        files={"file": ("payload.bin", b"arbitrary", "application/octet-stream")},
    )
    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "unsupported_format"


def test_enforces_upload_byte_limit(monkeypatch) -> None:
    monkeypatch.setattr(api, "settings", Settings(max_upload_bytes=10, max_voxels=100))
    response = client.post(
        "/api/v1/analyze",
        files={"file": ("large.png", b"x" * 11, "image/png")},
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "upload_too_large"
