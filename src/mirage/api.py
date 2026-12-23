"""FastAPI application exposing the MIRAGE research analysis pipeline."""

from __future__ import annotations

import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile
from starlette.formparsers import MultiPartException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mirage import __version__
from mirage.config import load_settings
from mirage.imaging import ImagingError, analyze_array, load_image_bytes

settings = load_settings()
MULTIPART_OVERHEAD_BYTES = 64 * 1024


class _RequestBodyTooLarge(MultiPartException):
    """Raised when the raw multipart request exceeds its configured bound."""

    def __init__(self) -> None:
        super().__init__("The multipart request exceeds the configured upload limit.")


class RequestSecurityMiddleware:
    """Bound raw upload bodies and add no-store/security headers to responses."""

    _SECURITY_HEADERS = (
        (b"x-content-type-options", b"nosniff"),
        (b"cache-control", b"no-store"),
        (b"referrer-policy", b"no-referrer"),
        (b"x-frame-options", b"DENY"),
    )

    def __init__(self, app: ASGIApp, max_upload_bytes: int) -> None:
        self.app = app
        self.max_request_bytes = max_upload_bytes + MULTIPART_OVERHEAD_BYTES

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def secure_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers.extend(
                    (name, value)
                    for name, value in self._SECURITY_HEADERS
                    if name not in present
                )
                message = {**message, "headers": headers}
            await send(message)

        if scope["method"] != "POST" or scope["path"] != "/api/v1/analyze":
            await self.app(scope, receive, secure_send)
            return

        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                declared_length = int(content_length)
            except ValueError:
                declared_length = 0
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

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content={
                "detail": {
                    "code": "request_too_large",
                    "message": "The multipart request exceeds the configured upload limit.",
                }
            },
        )
        await response(scope, receive, send)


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


@app.get("/healthz", tags=["operations"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "mirage", "version": __version__}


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
        "analysis": [
            "intensity_statistics",
            "intensity_entropy",
            "gradient_magnitude",
            "laplacian_variance_2d",
        ],
        "source_files_persisted": False,
        "clinical_diagnosis": False,
    }


@app.post("/api/v1/analyze", tags=["research"])
async def analyze(file: UploadFile = File(...)) -> dict[str, object]:  # noqa: B008
    try:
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
        loaded = load_image_bytes(file.filename or "upload", payload, settings.max_voxels)
        features = analyze_array(loaded.pixels, settings.max_voxels)
    except ImagingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from None

    return {
        "analysis_id": str(uuid.uuid4()),
        "format": loaded.image_format,
        "modality": loaded.modality,
        "features": features,
        "source_file_persisted": False,
        "interpretation": (
            "Quantitative research features only; not a diagnosis or "
            "clinical recommendation."
        ),
    }
