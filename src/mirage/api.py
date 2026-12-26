"""FastAPI application exposing the MIRAGE Medical Imaging Research Platform."""

from __future__ import annotations

import csv
import io
import logging
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Literal

import anyio
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.formparsers import MultiPartException
from starlette.responses import JSONResponse
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mirage import __version__
from mirage.config import load_settings
from mirage.imaging import ImagingError, LoadedImage, analyze_array, load_image_bytes
from mirage.storage import ResearchStore, UnsupportedDatabaseSchema

settings = load_settings()
MULTIPART_OVERHEAD_BYTES = 64 * 1024
analysis_limiter = anyio.CapacityLimiter(settings.max_concurrent_analyses)
logger = logging.getLogger("mirage.http")
research_store: ResearchStore | None = None
_store_lock = threading.Lock()
STATIC_DIR = Path(__file__).parent / "static"


def get_store() -> ResearchStore:
    """Create the persistent store lazily so importing the API has no disk side effect."""
    global research_store
    if research_store is None:
        with _store_lock:
            if research_store is None:
                research_store = ResearchStore(settings.database_path)
    return research_store


def _analyze_payload(
    filename: str, payload: bytes, max_voxels: int
) -> tuple[LoadedImage, dict[str, float | int | list[int]]]:
    """Decode and analyze an upload in a worker thread, outside the event loop."""
    loaded = load_image_bytes(filename, payload, max_voxels)
    features = analyze_array(loaded.pixels, max_voxels)
    return loaded, features


class _RequestBodyTooLarge(MultiPartException):
    """Raised when the raw multipart request exceeds its configured bound."""

    def __init__(self) -> None:
        super().__init__("The multipart request exceeds the configured upload limit.")


class RequestSecurityMiddleware:
    """Bound raw upload bodies and add request-correlation/security headers."""

    _SECURITY_HEADERS = (
        (b"x-content-type-options", b"nosniff"),
        (b"cache-control", b"no-store"),
        (b"referrer-policy", b"no-referrer"),
        (b"x-frame-options", b"DENY"),
        (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    )
    _CONTENT_SECURITY_POLICY = (
        b"default-src 'self'; img-src 'self' blob: data:; style-src 'self'; "
        b"script-src 'self'; connect-src 'self'; font-src 'self'; object-src 'none'; "
        b"base-uri 'self'; frame-ancestors 'none'"
    )

    def __init__(self, app: ASGIApp, max_upload_bytes: int) -> None:
        self.app = app
        self.max_request_bytes = max_upload_bytes + MULTIPART_OVERHEAD_BYTES

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex
        started_at = time.perf_counter()
        response_status = 500

        async def secure_send(message: Message) -> None:
            nonlocal response_status
            if message["type"] == "http.response.start":
                response_status = int(message["status"])
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers.extend(
                    (name, value)
                    for name, value in self._SECURITY_HEADERS
                    if name not in present
                )
                headers = [
                    (name, value)
                    for name, value in headers
                    if name.lower() not in {b"x-request-id", b"content-security-policy"}
                ]
                headers.append((b"x-request-id", request_id.encode("ascii")))
                if scope["path"] == "/" or scope["path"].startswith("/static/"):
                    headers.append(
                        (b"content-security-policy", self._CONTENT_SECURITY_POLICY)
                    )
                message = {**message, "headers": headers}
            await send(message)

        try:
            if scope["method"] != "POST" or scope["path"] != "/api/v1/analyze":
                await self.app(scope, receive, secure_send)
                return

            content_lengths = [
                value
                for name, value in scope.get("headers", [])
                if name.lower() == b"content-length"
            ]
            if len(content_lengths) > 1:
                await self._reject(
                    scope,
                    receive,
                    secure_send,
                    status_code=400,
                    code="invalid_content_length",
                    message="The request contains an invalid Content-Length header.",
                )
                return

            if content_lengths:
                try:
                    declared_text = content_lengths[0].decode("ascii")
                    if not declared_text.isdecimal():
                        raise ValueError("Content-Length must contain decimal digits.")
                    declared_length = int(declared_text)
                except (UnicodeDecodeError, ValueError):
                    await self._reject(
                        scope,
                        receive,
                        secure_send,
                        status_code=400,
                        code="invalid_content_length",
                        message="The request contains an invalid Content-Length header.",
                    )
                    return
                if declared_length > self.max_request_bytes:
                    await self._reject(scope, receive, secure_send)
                    return

            received_bytes = 0

            async def limited_receive() -> Message:
                nonlocal received_bytes
                message = await receive()
                if message["type"] == "http.request":
                    received_bytes += len(message.get("body", b""))
                    if received_bytes > self.max_request_bytes:
                        raise _RequestBodyTooLarge()
                return message

            try:
                await self.app(scope, limited_receive, secure_send)
            except _RequestBodyTooLarge:
                await self._reject(scope, receive, secure_send)
        finally:
            duration_ms = (time.perf_counter() - started_at) * 1000
            logger.info(
                "request_id=%s method=%s path=%s status_code=%d duration_ms=%.2f",
                request_id,
                scope["method"],
                scope["path"],
                response_status,
                duration_ms,
            )

    @staticmethod
    async def _reject(
        scope: Scope,
        receive: Receive,
        send: Send,
        *,
        status_code: int = 413,
        code: str = "request_too_large",
        message: str = "The multipart request exceeds the configured upload limit.",
    ) -> None:
        response = JSONResponse(
            status_code=status_code,
            content={"detail": {"code": code, "message": message}},
        )
        await response(scope, receive, send)


class StudyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Study name cannot be blank.")
        return value


class StudyStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["active", "archived"]


app = FastAPI(
    title="MIRAGE Medical Imaging Pattern Analysis Research Platform",
    version=__version__,
    description=(
        "A research utility for reproducible, non-diagnostic image statistics. "
        "It is not intended for clinical diagnosis or treatment decisions."
    ),
)
app.add_middleware(
    RequestSecurityMiddleware,
    max_upload_bytes=settings.max_upload_bytes,
)


@app.exception_handler(sqlite3.Error)
async def database_error_handler(_request, exc: sqlite3.Error) -> JSONResponse:
    logger.error("research_database_error error_type=%s", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "database_unavailable",
                "message": "The research database is temporarily unavailable.",
            }
        },
    )


@app.exception_handler(UnsupportedDatabaseSchema)
async def unsupported_database_schema_handler(
    _request, exc: UnsupportedDatabaseSchema
) -> JSONResponse:
    logger.error("research_database_schema_unsupported error_type=%s", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={
            "detail": {
                "code": "database_schema_unsupported",
                "message": "The database schema is newer than this MIRAGE version supports.",
            }
        },
    )


@app.get("/", include_in_schema=False)
async def web_application() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/healthz", tags=["operations"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "mirage", "version": __version__}


@app.get("/readyz", tags=["operations"])
async def readiness() -> dict[str, str]:
    try:
        get_store().health_check()
    except (sqlite3.Error, OSError):
        raise HTTPException(
            status_code=503,
            detail={
                "code": "database_unavailable",
                "message": "The research database is unavailable.",
            },
        ) from None
    return {
        "status": "ready",
        "service": "mirage",
        "version": __version__,
        "database": "ok",
    }


@app.get("/api/v1/capabilities", tags=["research"])
async def capabilities() -> dict[str, object]:
    import importlib.util

    formats = ["PNG", "JPEG", "TIFF"]
    if importlib.util.find_spec("pydicom") is not None:
        formats.append("DICOM")
    if importlib.util.find_spec("nibabel") is not None:
        formats.append("NIFTI")
    return {
        "supported_formats": formats,
        "max_upload_bytes": settings.max_upload_bytes,
        "max_voxels": settings.max_voxels,
        "max_concurrent_analyses": settings.max_concurrent_analyses,
        "analysis": [
            "intensity_statistics",
            "intensity_entropy",
            "gradient_magnitude",
            "laplacian_variance_2d",
        ],
        "source_files_persisted": False,
        "derived_results_persisted": True,
        "clinical_diagnosis": False,
    }


@app.get("/api/v1/dashboard/summary", tags=["research"])
async def dashboard_summary() -> dict[str, object]:
    return get_store().dashboard_summary()


@app.get("/api/v1/studies", tags=["research"])
async def list_studies(
    status: Literal["active", "archived"] | None = None,
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, object]:
    records, total = get_store().list_studies(
        status=status, query=q, limit=limit, offset=offset
    )
    return {"items": records, "total": total, "limit": limit, "offset": offset}


@app.post("/api/v1/studies", status_code=201, tags=["research"])
async def create_study(payload: StudyCreate) -> dict[str, object]:
    study = get_store().create_study(payload.name, payload.description)
    return {"item": study}


@app.get("/api/v1/studies/{study_id}", tags=["research"])
async def get_study(study_id: str) -> dict[str, object]:
    study = get_store().get_study(study_id)
    if study is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "study_not_found", "message": "The requested study does not exist."},
        )
    return {"item": study}


@app.patch("/api/v1/studies/{study_id}", tags=["research"])
async def update_study(study_id: str, payload: StudyStatusUpdate) -> dict[str, object]:
    study = get_store().set_study_status(study_id, payload.status)
    if study is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "study_not_found", "message": "The requested study does not exist."},
        )
    return {"item": study}


def _csv_value(value: object) -> object:
    if isinstance(value, list):
        return "x".join(str(item) for item in value)
    if value is None:
        return ""
    return value


def _safe_csv_text(value: object) -> str:
    """Neutralize spreadsheet formula prefixes in user-controlled text cells."""
    text = "" if value is None else str(value)
    if text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@app.get("/api/v1/analyses/export.csv", tags=["research"])
async def export_analyses(
    study_id: str | None = None,
    limit: int = Query(default=10000, ge=1, le=10000),
) -> Response:
    records, total = get_store().list_analyses(study_id=study_id, limit=limit, offset=0)
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "analysis_id",
            "study_id",
            "study_name",
            "created_at",
            "format",
            "modality",
            "shape",
            "voxel_count",
            "finite_fraction",
            "intensity_min",
            "intensity_max",
            "intensity_mean",
            "intensity_std",
            "intensity_entropy_bits",
            "nonzero_fraction",
            "gradient_magnitude_mean",
            "laplacian_variance",
        ]
    )
    for record in records:
        features = record["features"]
        writer.writerow(
            [
                record["id"],
                record["study_id"] or "",
                _safe_csv_text(record["study_name"]),
                record["created_at"],
                record["image_format"],
                record["modality"] or "",
                _csv_value(features.get("shape")),
                features.get("voxel_count", ""),
                features.get("finite_fraction", ""),
                features.get("intensity_min", ""),
                features.get("intensity_max", ""),
                features.get("intensity_mean", ""),
                features.get("intensity_std", ""),
                features.get("intensity_entropy_bits", ""),
                features.get("nonzero_fraction", ""),
                features.get("gradient_magnitude_mean", ""),
                features.get("laplacian_variance", ""),
            ]
        )
    if total > len(records):
        logger.warning(
            "research_export_truncated exported_rows=%d total_rows=%d",
            len(records),
            total,
        )
    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="mirage-analyses.csv"'},
    )


@app.get("/api/v1/analyses", tags=["research"])
async def list_analyses(
    study_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, object]:
    records, total = get_store().list_analyses(
        study_id=study_id, limit=limit, offset=offset
    )
    return {"items": records, "total": total, "limit": limit, "offset": offset}


@app.get("/api/v1/analyses/{analysis_id}", tags=["research"])
async def get_analysis(analysis_id: str) -> dict[str, object]:
    record = get_store().get_analysis(analysis_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "analysis_not_found",
                "message": "The requested analysis does not exist.",
            },
        )
    return {"item": record}


@app.post("/api/v1/analyze", tags=["research"])
async def analyze(
    file: UploadFile = File(...),  # noqa: B008
    study_id: str | None = Form(default=None),
) -> dict[str, object]:
    async with analysis_limiter:
        try:
            if study_id is not None:
                study = get_store().get_study(study_id)
                if study is None:
                    raise HTTPException(
                        status_code=404,
                        detail={
                            "code": "study_not_found",
                            "message": "The selected study does not exist.",
                        },
                    )
                if study["status"] != "active":
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "code": "study_archived",
                            "message": "Archived studies cannot receive new analyses.",
                        },
                    )
            payload = await file.read(settings.max_upload_bytes + 1)
            if len(payload) > settings.max_upload_bytes:
                raise HTTPException(
                    status_code=413,
                    detail={
                        "code": "upload_too_large",
                        "message": "The upload exceeds the configured byte limit.",
                    },
                )
        finally:
            await file.close()

        try:
            loaded, features = await anyio.to_thread.run_sync(
                _analyze_payload,
                file.filename or "upload",
                payload,
                settings.max_voxels,
            )
        except ImagingError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": exc.code, "message": exc.message},
            ) from None

        analysis_id = str(uuid.uuid4())
        record = await anyio.to_thread.run_sync(
            get_store().save_analysis,
            analysis_id,
            study_id,
            loaded.image_format,
            loaded.modality,
            features,
        )

    return {
        "analysis_id": analysis_id,
        "study_id": study_id,
        "created_at": record["created_at"],
        "format": loaded.image_format,
        "modality": loaded.modality,
        "features": features,
        "source_file_persisted": False,
        "derived_result_persisted": True,
        "interpretation": (
            "Quantitative research features only; not a diagnosis or "
            "clinical recommendation."
        ),
    }


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
