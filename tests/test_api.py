import asyncio
import json
from io import BytesIO

import numpy as np
import starlette.formparsers
from fastapi.testclient import TestClient
from PIL import Image
from starlette.formparsers import MultiPartException
from starlette.requests import Request

from mirage import api
from mirage.api import RequestSecurityMiddleware, _RequestBodyTooLarge
from mirage.config import Settings

client = TestClient(api.app)


def _png_bytes() -> bytes:
    buffer = BytesIO()
    Image.fromarray(np.arange(16, dtype=np.uint8).reshape(4, 4)).save(buffer, format="PNG")
    return buffer.getvalue()


def _scope(headers: list[tuple[bytes, bytes]]) -> dict[str, object]:
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/analyze",
        "raw_path": b"/api/v1/analyze",
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }


def _response_status(messages: list[dict[str, object]]) -> int:
    response = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    return response["status"]


def _response_body(messages: list[dict[str, object]]) -> dict[str, object]:
    body = next(
        message["body"]
        for message in messages
        if message["type"] == "http.response.body"
    )
    return json.loads(body)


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


def test_rejects_declared_request_body_over_limit_before_reading() -> None:
    async def unexpected_app(scope, receive, send):
        raise AssertionError("The request should be rejected before form parsing.")

    middleware = RequestSecurityMiddleware(unexpected_app, max_upload_bytes=10)
    messages: list[dict[str, object]] = []
    receive_called = False

    async def receive():
        nonlocal receive_called
        receive_called = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    asyncio.run(
        middleware(
            _scope([(b"content-length", str(10 + 64 * 1024 + 1).encode())]),
            receive,
            send,
        )
    )

    assert receive_called is False
    assert _response_status(messages) == 413
    assert _response_body(messages)["detail"]["code"] == "request_too_large"


def test_rejects_streamed_request_body_over_limit() -> None:
    messages: list[dict[str, object]] = []
    chunks = iter(
        [
            {"type": "http.request", "body": b"x" * 40_000, "more_body": True},
            {"type": "http.request", "body": b"y" * 40_000, "more_body": True},
        ]
    )

    async def receive():
        return next(chunks)

    async def send(message):
        messages.append(message)

    async def downstream(scope, inner_receive, inner_send):
        while True:
            message = await inner_receive()
            if not message.get("more_body", False):
                break

    middleware = RequestSecurityMiddleware(downstream, max_upload_bytes=10)
    asyncio.run(middleware(_scope([]), receive, send))

    assert _response_status(messages) == 413
    assert _response_body(messages)["detail"]["code"] == "request_too_large"


def test_streamed_upload_rejection_closes_parser_temporary_file(monkeypatch) -> None:
    assert isinstance(_RequestBodyTooLarge(), MultiPartException)

    created_files = []
    original_spooled_file = starlette.formparsers.SpooledTemporaryFile

    def track_spooled_file(*args, **kwargs):
        temporary_file = original_spooled_file(*args, **kwargs)
        created_files.append(temporary_file)
        return temporary_file

    monkeypatch.setattr(
        starlette.formparsers, "SpooledTemporaryFile", track_spooled_file
    )

    boundary = b"mirage-upload-boundary"
    multipart_headers = (
        b"--"
        + boundary
        + b"\r\nContent-Disposition: form-data; name=\"file\"; filename=\"large.bin\"\r\n"
        + b"Content-Type: application/octet-stream\r\n\r\n"
    )
    chunks = iter(
        [
            {
                "type": "http.request",
                "body": multipart_headers + b"x" * 30_000,
                "more_body": True,
            },
            {
                "type": "http.request",
                "body": b"y" * 40_000,
                "more_body": True,
            },
        ]
    )
    messages: list[dict[str, object]] = []

    async def receive():
        return next(chunks)

    async def send(message):
        messages.append(message)

    async def parse_multipart(scope, inner_receive, inner_send):
        request = Request(scope, receive=inner_receive)
        await request.form()

    scope = _scope([(b"content-type", b"multipart/form-data; boundary=" + boundary)])
    middleware = RequestSecurityMiddleware(parse_multipart, max_upload_bytes=10)
    asyncio.run(middleware(scope, receive, send))

    assert _response_status(messages) == 413
    assert _response_body(messages)["detail"]["code"] == "request_too_large"
    assert len(created_files) == 1
    assert created_files[0].closed

def _run_analysis_middleware(
    headers: list[tuple[bytes, bytes]],
) -> tuple[list[dict[str, object]], bool]:
    messages: list[dict[str, object]] = []
    downstream_called = False

    async def downstream(scope, receive, send):
        nonlocal downstream_called
        downstream_called = True
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    middleware = RequestSecurityMiddleware(downstream, max_upload_bytes=10)
    asyncio.run(middleware(_scope(headers), receive, send))
    return messages, downstream_called


def test_http_responses_include_generated_request_id() -> None:
    response = client.get("/healthz")

    request_id = response.headers["x-request-id"]
    assert len(request_id) == 32
    assert all(character in "0123456789abcdef" for character in request_id)
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"


def test_rejects_malformed_content_length_before_form_parsing() -> None:
    messages, downstream_called = _run_analysis_middleware(
        [(b"content-length", b"not-a-number")]
    )

    assert downstream_called is False
    assert _response_status(messages) == 400
    assert _response_body(messages)["detail"]["code"] == "invalid_content_length"


def test_rejects_duplicate_content_length_before_form_parsing() -> None:
    messages, downstream_called = _run_analysis_middleware(
        [(b"content-length", b"12"), (b"content-length", b"12")]
    )

    assert downstream_called is False
    assert _response_status(messages) == 400
    assert _response_body(messages)["detail"]["code"] == "invalid_content_length"


def test_rejects_non_ascii_content_length_before_form_parsing() -> None:
    messages, downstream_called = _run_analysis_middleware(
        [(b"content-length", b"\\xff")]
    )

    assert downstream_called is False
    assert _response_status(messages) == 400
    assert _response_body(messages)["detail"]["code"] == "invalid_content_length"


def test_analysis_dispatches_to_anyio_worker_thread(monkeypatch) -> None:
    dispatched_functions = []
    original_run_sync = api.anyio.to_thread.run_sync

    async def recording_run_sync(function, *args, **kwargs):
        dispatched_functions.append(function)
        return await original_run_sync(function, *args, **kwargs)

    monkeypatch.setattr(api.anyio.to_thread, "run_sync", recording_run_sync)
    response = client.post(
        "/api/v1/analyze",
        files={"file": ("synthetic.png", _png_bytes(), "image/png")},
    )

    assert response.status_code == 200
    assert dispatched_functions == [api._analyze_payload]


def test_capabilities_report_configured_analysis_concurrency() -> None:
    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    assert response.json()["max_concurrent_analyses"] == 2

