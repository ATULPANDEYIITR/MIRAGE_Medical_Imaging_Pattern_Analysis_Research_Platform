import asyncio
import json
import sqlite3
from io import BytesIO

import numpy as np
import pytest
import starlette.formparsers
from fastapi.testclient import TestClient
from PIL import Image
from starlette.formparsers import MultiPartException
from starlette.requests import Request

from mirage import api
from mirage.api import RequestSecurityMiddleware, _RequestBodyTooLarge
from mirage.config import Settings
from mirage.security import PASSWORD_HASHER, new_token, token_hash
from mirage.storage import ResearchStore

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
        [(b"content-length", b"\xff")]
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
    assert any(function is api._analyze_payload for function in dispatched_functions)


def test_capabilities_report_configured_analysis_concurrency() -> None:
    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    assert response.json()["max_concurrent_analyses"] == 2



_TEST_PASSWORD_HASH = PASSWORD_HASHER.hash("Test-only-Admin-Password-2026!")


@pytest.fixture(autouse=True)
def isolated_research_store(tmp_path, monkeypatch) -> None:
    client.cookies.clear()
    client.headers.pop("X-MIRAGE-CSRF", None)
    store = ResearchStore(tmp_path / "test-mirage.sqlite3")
    monkeypatch.setattr(api, "research_store", store)
    user = store.create_user("test-admin", _TEST_PASSWORD_HASH, "admin")
    session_token = new_token()
    csrf_token = new_token()
    store.create_session(
        user["id"],
        token_hash(session_token),
        token_hash(csrf_token),
        3600,
    )
    client.cookies.set(api.SESSION_COOKIE_NAME, session_token)
    client.cookies.set(api.CSRF_COOKIE_NAME, csrf_token)
    client.headers["X-MIRAGE-CSRF"] = csrf_token


def test_web_application_and_static_assets_are_served() -> None:
    page = client.get("/")
    script = client.get("/static/app.js")
    stylesheet = client.get("/static/app.css")

    assert page.status_code == 200
    assert "MIRAGE" in page.text
    assert page.headers["content-security-policy"].startswith("default-src 'self'")
    assert script.status_code == 200
    assert '"use strict"' in script.text
    assert stylesheet.status_code == 200


def test_readiness_checks_database() -> None:
    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json()["database"] == "ok"


def test_create_search_and_archive_study() -> None:
    created = client.post(
        "/api/v1/studies",
        json={"name": "  Texture Study  ", "description": "  Synthetic cohort A  "},
    )
    assert created.status_code == 201
    study = created.json()["item"]
    assert study["name"] == "Texture Study"
    assert study["description"] == "Synthetic cohort A"
    assert study["status"] == "active"

    listing = client.get("/api/v1/studies", params={"q": "Texture"})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["id"] == study["id"]

    archived = client.patch(
        f"/api/v1/studies/{study['id']}", json={"status": "archived"}
    )
    assert archived.status_code == 200
    assert archived.json()["item"]["status"] == "archived"

    active = client.get("/api/v1/studies", params={"status": "active"})
    assert active.json()["total"] == 0


def test_study_creation_rejects_blank_and_extra_fields() -> None:
    blank = client.post("/api/v1/studies", json={"name": "   "})
    extra = client.post(
        "/api/v1/studies",
        json={"name": "Valid", "patient_name": "not-allowed"},
    )

    assert blank.status_code == 422
    assert extra.status_code == 422


def test_analyze_persists_only_derived_result_in_selected_study() -> None:
    study_response = client.post("/api/v1/studies", json={"name": "Synthetic Study"})
    study_id = study_response.json()["item"]["id"]

    response = client.post(
        "/api/v1/analyze",
        data={"study_id": study_id},
        files={"file": ("private-name.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["study_id"] == study_id
    assert body["source_file_persisted"] is False
    assert body["derived_result_persisted"] is True
    assert "private-name.png" not in response.text

    listing = client.get("/api/v1/analyses", params={"study_id": study_id})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    record = listing.json()["items"][0]
    assert record["features"]["shape"] == [4, 4]
    assert record["image_format"] == "PNG"
    assert record["study_name"] == "Synthetic Study"

    detail = client.get(f"/api/v1/analyses/{body['analysis_id']}")
    assert detail.status_code == 200
    assert detail.json()["item"]["study_id"] == study_id


def test_archived_study_rejects_new_analysis() -> None:
    study = client.post("/api/v1/studies", json={"name": "Archive me"}).json()["item"]
    client.patch(f"/api/v1/studies/{study['id']}", json={"status": "archived"})

    response = client.post(
        "/api/v1/analyze",
        data={"study_id": study["id"]},
        files={"file": ("scan.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "study_archived"


def test_analysis_csv_export_contains_derived_fields_only() -> None:
    response = client.post(
        "/api/v1/analyze",
        files={"file": ("patient-file.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 200

    export = client.get("/api/v1/analyses/export.csv")
    assert export.status_code == 200
    assert "text/csv" in export.headers["content-type"]
    assert "analysis_id" in export.text
    assert "intensity_mean" in export.text
    assert "patient-file.png" not in export.text


def test_dashboard_summary_counts_workspace_records() -> None:
    client.post("/api/v1/studies", json={"name": "Count me"})
    client.post(
        "/api/v1/analyze",
        files={"file": ("scan.png", _png_bytes(), "image/png")},
    )

    response = client.get("/api/v1/dashboard/summary")
    assert response.status_code == 200
    assert response.json()["active_studies"] == 1
    assert response.json()["total_analyses"] == 1


def test_capabilities_disclose_derived_result_persistence() -> None:
    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    assert response.json()["derived_results_persisted"] is True
    assert response.json()["source_files_persisted"] is False


def test_csv_export_neutralizes_formula_like_study_names() -> None:
    study = client.post(
        "/api/v1/studies",
        json={"name": '=HYPERLINK("https://example.invalid","open")'},
    ).json()["item"]
    response = client.post(
        "/api/v1/analyze",
        data={"study_id": study["id"]},
        files={"file": ("scan.png", _png_bytes(), "image/png")},
    )
    assert response.status_code == 200

    export = client.get(
        "/api/v1/analyses/export.csv",
        params={"study_id": study["id"]},
    )

    assert export.status_code == 200
    assert "'=HYPERLINK" in export.text


def test_protected_api_rejects_anonymous_requests() -> None:
    client.cookies.clear()
    client.headers.pop("X-MIRAGE-CSRF", None)

    response = client.get("/api/v1/dashboard/summary")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "authentication_required"


def test_login_creates_httponly_session_and_csrf_cookie() -> None:
    client.cookies.clear()
    client.headers.pop("X-MIRAGE-CSRF", None)

    response = client.post(
        "/api/v1/auth/login",
        json={"username": "TEST-ADMIN", "password": "Test-only-Admin-Password-2026!"},
    )

    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"
    assert response.cookies.get(api.SESSION_COOKIE_NAME)
    assert response.cookies.get(api.CSRF_COOKIE_NAME)
    assert "httponly" in response.headers.get("set-cookie", "").casefold()
    assert client.get("/api/v1/auth/me").json()["user"]["username"] == "test-admin"


def test_login_rejects_invalid_credentials_and_throttles_retries(monkeypatch) -> None:
    client.cookies.clear()
    client.headers.pop("X-MIRAGE-CSRF", None)
    monkeypatch.setattr(
        api,
        "settings",
        Settings(login_max_attempts=2, login_window_seconds=60, login_lock_seconds=60),
    )

    first = client.post(
        "/api/v1/auth/login",
        json={"username": "test-admin", "password": "incorrect-password"},
    )
    second = client.post(
        "/api/v1/auth/login",
        json={"username": "test-admin", "password": "incorrect-password"},
    )
    third = client.post(
        "/api/v1/auth/login",
        json={"username": "test-admin", "password": "Test-only-Admin-Password-2026!"},
    )

    assert first.status_code == 401
    assert second.status_code == 429
    assert third.status_code == 429


def test_csrf_header_is_required_for_authenticated_mutations() -> None:
    client.headers.pop("X-MIRAGE-CSRF", None)

    response = client.post("/api/v1/studies", json={"name": "Missing CSRF"})

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "csrf_validation_failed"


def test_viewer_can_read_but_cannot_change_research_data() -> None:
    store = api.get_store()
    viewer = store.create_user("viewer-user", _TEST_PASSWORD_HASH, "viewer")
    client.cookies.clear()
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "viewer-user", "password": "Test-only-Admin-Password-2026!"},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]
    client.headers["X-MIRAGE-CSRF"] = csrf

    readable = client.get("/api/v1/dashboard/summary")
    forbidden = client.post("/api/v1/studies", json={"name": "Viewer write attempt"})

    assert readable.status_code == 200
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"]["code"] == "permission_denied"
    assert store.get_user(viewer["id"])["role"] == "viewer"


def test_admin_can_create_users_and_cannot_remove_last_admin() -> None:
    created = client.post(
        "/api/v1/users",
        json={
            "username": "researcher-one",
            "password": "Researcher-Account-Password-2026!",
            "role": "researcher",
        },
    )
    assert created.status_code == 201
    user = created.json()["item"]
    assert user["role"] == "researcher"

    last_admin = client.patch(
        f"/api/v1/users/{client.get('/api/v1/auth/me').json()['user']['id']}",
        json={"role": "viewer"},
    )
    assert last_admin.status_code == 409
    assert last_admin.json()["detail"]["code"] == "cannot_change_own_admin_access"

    disabled = client.patch(
        f"/api/v1/users/{user['id']}",
        json={"is_active": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["item"]["is_active"] is False


def test_password_change_revokes_current_session() -> None:
    response = client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "Test-only-Admin-Password-2026!",
            "new_password": "Changed-Admin-Password-2026!",
        },
    )

    assert response.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "test-admin", "password": "Changed-Admin-Password-2026!"},
    )
    assert login.status_code == 200


def test_admin_audit_endpoint_lists_account_activity() -> None:
    client.post(
        "/api/v1/users",
        json={
            "username": "audited-user",
            "password": "Audited-User-Password-2026!",
            "role": "viewer",
        },
    )
    response = client.get("/api/v1/audit-events")

    assert response.status_code == 200
    actions = [event["action"] for event in response.json()["items"]]
    assert "user_created" in actions


def test_readiness_returns_503_for_a_newer_database_schema(
    tmp_path, monkeypatch
) -> None:
    database_path = tmp_path / "future-schema.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA user_version = 99")

    monkeypatch.setattr(
        api,
        "settings",
        Settings(database_path=str(database_path)),
    )
    monkeypatch.setattr(api, "research_store", None)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "database_schema_unsupported"

    setup_status = client.get("/api/v1/auth/setup-status")
    assert setup_status.status_code == 503
    assert setup_status.json()["detail"]["code"] == "database_schema_unsupported"


def test_research_mutations_are_attributed_in_audit_events() -> None:
    created = client.post(
        "/api/v1/studies",
        json={"name": "Audit workflow study"},
    )
    assert created.status_code == 201
    study_id = created.json()["item"]["id"]

    archived = client.patch(
        f"/api/v1/studies/{study_id}",
        json={"status": "archived"},
    )
    reopened = client.patch(
        f"/api/v1/studies/{study_id}",
        json={"status": "active"},
    )
    assert archived.status_code == 200
    assert reopened.status_code == 200

    analysis = client.post(
        "/api/v1/analyze",
        data={"study_id": study_id},
        files={"file": ("not-stored-source.png", _png_bytes(), "image/png")},
    )
    assert analysis.status_code == 200

    export = client.get(
        "/api/v1/analyses/export.csv",
        params={"study_id": study_id},
    )
    assert export.status_code == 200

    response = client.get("/api/v1/audit-events", params={"limit": 100})
    assert response.status_code == 200
    events = response.json()["items"]
    expected_actions = {
        "study_created",
        "study_status_updated",
        "analysis_created",
        "analysis_exported",
    }
    matching = [event for event in events if event["action"] in expected_actions]

    assert expected_actions.issubset({event["action"] for event in matching})
    assert all(event["actor_username"] == "test-admin" for event in matching)
    assert all(event["request_id"] for event in matching)
    analysis_event = next(event for event in matching if event["action"] == "analysis_created")
    assert analysis_event["details"]["study_id"] == study_id
    assert "filename" not in analysis_event["details"]
    assert "not-stored-source.png" not in response.text


def test_setup_status_requires_an_active_administrator(tmp_path, monkeypatch) -> None:
    store = ResearchStore(tmp_path / "setup-state.sqlite3")
    store.create_user("researcher-only", _TEST_PASSWORD_HASH, "researcher")
    monkeypatch.setattr(api, "research_store", store)

    response = client.get("/api/v1/auth/setup-status")

    assert response.status_code == 200
    assert response.json()["initialized"] is False
