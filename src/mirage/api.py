"""FastAPI application exposing the MIRAGE research analysis pipeline."""

from __future__ import annotations

import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile

from mirage import __version__
from mirage.config import load_settings
from mirage.imaging import ImagingError, analyze_array, load_image_bytes

settings = load_settings()
app = FastAPI(
    title="MIRAGE Medical Imaging Pattern Analysis Research Platform",
    version=__version__,
    description=(
        "A research utility for reproducible, non-diagnostic image statistics. "
        "It is not intended for clinical diagnosis or treatment decisions."
    ),
)


@app.middleware("http")
async def add_security_headers(request, call_next):  # type: ignore[no-untyped-def]
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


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
    chunks: list[bytes] = []
    total_bytes = 0
    try:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > settings.max_upload_bytes:
                raise HTTPException(
                    status_code=413,
                    detail={
                        "code": "upload_too_large",
                        "message": "The upload exceeds the configured byte limit.",
                    },
                )
            chunks.append(chunk)
    finally:
        await file.close()

    payload = b"".join(chunks)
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
