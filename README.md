# MIRAGE Medical Imaging Pattern Analysis Research Platform

MIRAGE is a research utility for inspecting medical-image files and calculating reproducible, non-diagnostic image statistics. It provides a bounded FastAPI service, multi-format image decoding, and a deterministic feature-extraction pipeline.

> **Research use only.** MIRAGE is not a medical device, is not validated for clinical use, and must not be used to diagnose, screen, triage, monitor, or choose treatment for a person. Its numerical features are not clinical findings.

## Features

- Versioned HTTP API with health and capability endpoints.
- PNG/JPEG raster support and multi-page TIFF stacks using Pillow. TIFF stacks are exposed as 3D volumes.
- DICOM support using pydicom and NIfTI support using nibabel.
- Raw multipart request-body, file-byte, and decoded-pixel limits; dimensionality checks; and explicit error responses.
- Deterministic intensity range/mean/standard deviation, histogram entropy, nonzero fraction, gradient magnitude, and 2D Laplacian variance.
- A raw-body ASGI guard rejects oversized multipart uploads before form parsing; malformed or duplicated `Content-Length` headers are rejected, and file/decoded-pixel limits are enforced. Uploads are processed transiently. Source images are not stored by the application, and submitted filenames or patient-identifying DICOM fields are not returned.
- CPU-heavy decoding and feature extraction run in AnyIO worker threads, with a configurable per-process concurrency limit to avoid blocking the ASGI event loop or allowing unlimited simultaneous analyses.
- Normal API responses and middleware-generated ingress rejections include a server-generated `X-Request-ID`; key-value request logs record method, route, status, and duration without logging request bodies, query strings, filenames, or image metadata.
- Unit and API tests, GitHub Actions CI, dependency update automation, and a non-root container profile.

## Requirements

- Python 3.11 or newer.
- pip.
- Optional for container use: Docker Engine and Docker Compose.

DICOM and NIfTI decoders are installed by the standard requirements file. DICOM files using transfer syntaxes without an available decoder will be rejected with a safe error response.

## Local setup

```bash
git clone https://github.com/ATULPANDEYIITR/MIRAGE_Medical_Imaging_Pattern_Analysis_Research_Platform.git
cd MIRAGE_Medical_Imaging_Pattern_Analysis_Research_Platform
python -m venv .venv
```

Activate the virtual environment:

```powershell
.venv\Scripts\Activate.ps1
```

On macOS or Linux:

```bash
source .venv/bin/activate
```

Install and run:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m uvicorn mirage.api:app --app-dir src --host 127.0.0.1 --port 8000
```

Open the interactive API documentation at `http://127.0.0.1:8000/docs`.

## API usage

Check service health:

```bash
curl http://127.0.0.1:8000/healthz
```

Inspect enabled formats and configured limits:

```bash
curl http://127.0.0.1:8000/api/v1/capabilities
```

Analyze one image:

```bash
curl --fail-with-body -X POST \
  -F "file=@sample.png" \
  http://127.0.0.1:8000/api/v1/analyze
```

The response contains an analysis identifier, file format, optional constrained modality code, feature values, and a research-use notice. It does not contain the original filename or source pixels. The `X-Request-ID` response header can be matched to the server's request log entry.

## Analysis output

| Feature | Description |
| --- | --- |
| `shape` | 2D image or 3D volume dimensions |
| `voxel_count` | Total decoded pixel/voxel count |
| `finite_fraction` | Fraction of finite pixel values |
| `intensity_min`, `intensity_max` | Minimum and maximum finite intensity |
| `intensity_mean`, `intensity_std` | Mean and population standard deviation |
| `intensity_entropy_bits` | Shannon entropy of a 64-bin intensity histogram |
| `nonzero_fraction` | Fraction of finite values not equal to zero |
| `gradient_magnitude_mean` | Mean gradient magnitude across dimensions |
| `laplacian_variance` | 2D Laplacian variance, included for 2D images only |

Raster images are converted to 8-bit grayscale before analysis. Multi-page TIFF frames must have identical dimensions and are loaded as a 3D stack. DICOM pixel values use the dataset rescale slope/intercept when present; modality lookup tables, VOI/window transforms, and presentation states are not applied. NIfTI scaling is handled by nibabel. Gradient features are calculated in array-index units: DICOM pixel spacing and NIfTI affine voxel spacing/orientation are not applied, and image axes are not canonicalized. The calculations are descriptive and do not infer anatomy, pathology, image quality acceptance, or clinical outcomes. Values from different modalities, scanners, protocols, spacing, and preprocessing pipelines may not be directly comparable.

## Configuration

Copy `.env.example` to `.env` when using Docker Compose, then change values only after considering memory limits.

| Variable | Default | Meaning |
| --- | ---: | --- |
| `MIRAGE_MAX_UPLOAD_BYTES` | `26214400` | Maximum upload size in bytes (25 MiB) |
| `MIRAGE_MAX_VOXELS` | `10000000` | Maximum decoded pixels/voxels |
| `MIRAGE_MAX_CONCURRENT_ANALYSES` | `2` | Maximum simultaneous upload/decode/analysis requests per application process |

Invalid or non-positive values cause startup to fail rather than silently disabling limits. The concurrency limit is per process; multiple Uvicorn workers each receive their own independent limit.

## Tests and code quality

```bash
python -m pip install -r requirements-dev.txt
ruff check .
pytest --cov=mirage --cov-report=term-missing --cov-fail-under=80
python -m pip wheel --no-deps --wheel-dir dist .
python -m compileall -q src main.py tests
```

GitHub Actions runs Ruff, tests with an 80% coverage threshold, wheel builds, and bytecode compilation on Python 3.11, 3.12, and 3.13. Separate jobs audit resolved dependencies and build/run the restricted Docker Compose service. The final pull-request validation for the asynchronous-analysis and request-hardening upgrade, [run 51909083923](https://github.com/ATULPANDEYIITR/MIRAGE_Medical_Imaging_Pattern_Analysis_Research_Platform/actions/runs/51909083923), passed all five jobs. Each Python version ran 51 tests with 96.98% coverage; lint, wheel build, compilation, dependency audit, and Docker Compose smoke checks also passed. The dependency audit retains the documented exception for CVE-2026-137940.

## Container deployment

The Compose configuration binds the service to `127.0.0.1:8000`, runs as a non-root user, uses a read-only root filesystem, drops Linux capabilities, and provides a health check.

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
```

Stop the service:

```bash
docker compose down
```

The API has no authentication or authorization layer. Do not expose it directly to the internet or connect it to real patient data. Any institutional deployment requires an approved identity layer, TLS, access control, audit logging, retention policy, privacy/security review, and clinical governance. Those capabilities are not supplied by this release.

## Architecture

```text
HTTP multipart upload
        |
        v
FastAPI upload-size guard
        |
        v
Format detection and bounded decoder
  | raster | DICOM | NIfTI |
        |
        v
2D/3D NumPy pixel array
        |
        v
Deterministic descriptive features
        |
        v
JSON response (no source-file persistence)
```

- `src/mirage/api.py`: FastAPI routes, upload limits, and safe response shaping.
- `src/mirage/imaging.py`: format decoders, dimensionality checks, and feature extraction.
- `src/mirage/config.py`: validated runtime limits.
- `tests/`: core and API regression tests.

## Privacy and security

- The application does not persist source images. Multipart uploads are closed after being read; NIfTI decoding uses a temporary file which is removed after loading.
- DICOM parsing uses the pixel data and a constrained modality code for its result. Patient name, ID, birth date, institution, and other identifying fields are not returned or persisted.
- Request filenames are not echoed in API responses or application logs.
- The raw multipart body is capped before Starlette parses it, malformed/duplicated `Content-Length` headers are rejected, and file/voxel limits are enforced again at the analysis boundary. Raster decompression-bomb warnings are treated as errors.
- Image decoding and numerical analysis are bounded by a per-process capacity limiter and executed in worker threads rather than on the asynchronous event loop.
- Normal API responses and middleware-generated ingress rejections receive a generated correlation ID. Request logs contain only method, fixed route path, status, and duration; request bodies, query strings, filenames, and DICOM metadata are not logged.
- `.dockerignore` excludes local secrets, image files, medical-image formats, data/upload directories, Git metadata, and development artifacts from the Docker build context.
- The service does not implement user identity, authentication, authorization, tenant isolation, audit trails, encryption-at-rest, or clinical data retention controls. Keep it on localhost or behind an approved security boundary. See [docs/SECURITY.md](docs/SECURITY.md) for the explicit security boundary and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the request-processing model.
- **Temporary Pillow advisory exception:** CVE-2026-137940 affects explicit `PIL.ImageMath` integer division/modulo on mode-I TIFF data. MIRAGE does not import or call `PIL.ImageMath`. The current upstream advisory lists no patched release; CI excludes only this CVE from `pip-audit` and continues checking every other dependency. Remove the exception when Pillow publishes a fix.
- Do not upload identifiable patient information to an unapproved environment.

## Troubleshooting

- **`dependency_missing`**: reinstall the pinned dependency ranges with `python -m pip install -r requirements.txt`.
- **`unsupported_format`**: use a PNG, JPEG, TIFF, DICOM (`.dcm`), or NIfTI (`.nii`/`.nii.gz`) file.
- **`image_too_large` / `upload_too_large`**: use a smaller image or adjust configured limits after reviewing available memory.
- **`invalid_dicom`**: check that the file contains image pixel data and that its transfer syntax is supported by the installed pydicom decoder stack.
- **`invalid_nifti`**: verify that the file is a valid NIfTI-1 or NIfTI-2 image.
- **Port already in use**: select another port in the Uvicorn command and update the local Compose port mapping if needed.

## License

No license has been granted by this repository. All rights are reserved unless the repository owner adds an explicit license.
