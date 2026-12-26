# MIRAGE Medical Imaging Pattern Analysis Research Platform

MIRAGE is a research utility for inspecting medical-image files and calculating reproducible, non-diagnostic image statistics. It provides a bounded FastAPI service, multi-format image decoding, and a deterministic feature-extraction pipeline.

> **Research use only.** MIRAGE is not a medical device, is not validated for clinical use, and must not be used to diagnose, screen, triage, monitor, or choose treatment for a person. Its numerical features are not clinical findings.

## Features

- Responsive browser dashboard for study organization, image analysis, saved-result browsing, and CSV export.
- Versioned HTTP API with liveness, database readiness, capabilities, study, analysis, and export endpoints.
- PNG/JPEG raster support and multi-page TIFF stacks using Pillow. TIFF stacks are exposed as 3D volumes.
- DICOM support using pydicom and NIfTI support using nibabel.
- Raw multipart request-body, file-byte, and decoded-pixel limits; dimensionality checks; and explicit error responses.
- Deterministic intensity range/mean/standard deviation, histogram entropy, nonzero fraction, gradient magnitude, and 2D Laplacian variance.
- SQLite-backed study metadata and derived analysis history. Original source images, source pixels, and submitted filenames are not retained.
- Study search, active/archived lifecycle, paginated analysis history, per-study filtering, and CSV export of up to 10,000 result rows per request.
- Local account authentication with Argon2id password hashes, server-side sessions, CSRF protection, login throttling, and administrator/researcher/viewer roles.
- Administrator user management, last-admin protection, session revocation, and paginated user-attributed audit events for account and research operations, with a Recent Activity view for administrators.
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

Create the first administrator with `python scripts/manage_users.py create-admin --username mirage-admin`, then open `http://127.0.0.1:8000`. The interactive API documentation is at `http://127.0.0.1:8000/docs`; database readiness is at `http://127.0.0.1:8000/readyz`.

## API usage

Check service health:

```bash
curl http://127.0.0.1:8000/healthz
```

Inspect enabled formats and configured limits:

```bash
curl http://127.0.0.1:8000/api/v1/capabilities
```

Sign in first. Replace the example password with your administrator or researcher account password:

```bash
curl --fail-with-body -c mirage-cookies.txt -X POST \
  -H "Content-Type: application/json" \
  -d '{"username":"mirage-admin","password":"YOUR_PASSWORD"}' \
  http://127.0.0.1:8000/api/v1/auth/login \
  -o mirage-login.json

CSRF_TOKEN=$(python -c 'import json; print(json.load(open("mirage-login.json"))["csrf_token"])')
```

Analyze one image:

```bash
curl --fail-with-body -b mirage-cookies.txt -X POST \
  -H "X-MIRAGE-CSRF: $CSRF_TOKEN" \
  -F "file=@sample.png" \
  http://127.0.0.1:8000/api/v1/analyze
```

The browser handles the session cookie and CSRF header automatically. Keep the cookie file and login response private, then delete them when finished.

The response contains an analysis identifier, optional study identifier, file format, optional constrained modality code, feature values, and a research-use notice. The derived result is persisted to SQLite; the original filename and source pixels are not. The `X-Request-ID` response header can be matched to the server's request log entry.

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
| `MIRAGE_DATABASE_PATH` | `data/mirage.sqlite3` | Persistent SQLite database file path |
| `MIRAGE_SESSION_TTL_SECONDS` | `28800` | Maximum session lifetime |
| `MIRAGE_LOGIN_MAX_ATTEMPTS` | `5` | Failed sign-ins before temporary lock |
| `MIRAGE_LOGIN_WINDOW_SECONDS` | `900` | Failed sign-in counting window |
| `MIRAGE_LOGIN_LOCK_SECONDS` | `900` | Temporary lock duration |
| `MIRAGE_COOKIE_SECURE` | `false` | Set the Secure cookie attribute; use `true` over HTTPS |

Invalid or non-positive numeric values cause startup to fail rather than silently disabling limits. The concurrency limit is per process; multiple Uvicorn workers each receive their own independent limit. The database directory is created on first use. Docker Compose overrides the database path to a named persistent volume.

## Tests and code quality

```bash
python -m pip install -r requirements-dev.txt
ruff check .
pytest --cov=mirage --cov-report=term-missing --cov-fail-under=80
python -m pip wheel --no-deps --wheel-dir dist .
python -m compileall -q src main.py tests
```

GitHub Actions runs Ruff, unit/API/database tests with an 80% coverage threshold, wheel builds, bytecode compilation, dependency auditing, and a Docker Compose smoke test on Python 3.11, 3.12, and 3.13. The current development branch adds persistence, browser assets, and backup/restore tests; use the latest pull-request CI run for the verified totals. The dependency audit retains the documented, narrow exception for CVE-2026-137940.

## Container deployment

The Compose configuration binds the service to `127.0.0.1:8000`, runs as a non-root user, uses a read-only root filesystem, drops Linux capabilities, and persists the SQLite database in the `mirage-data` named volume. The health check calls `/readyz`, which verifies database connectivity. After the first start, create the initial administrator with `docker compose exec -it mirage python scripts/manage_users.py create-admin --username mirage-admin`.

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
```

Stop the service without removing its named database volume:

```bash
docker compose down
```

Do not use `docker compose down -v` unless you intend to delete the saved workspace. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for backup and restore commands. The application includes local account authentication and role-based access control, but does not implement SSO/MFA, tenant isolation, TLS termination, immutable institutional audit trails, encryption-at-rest, or clinical validation. Do not expose it directly to the internet or connect it to real patient data. An institutional deployment still requires an approved identity boundary, TLS, audit/retention controls, privacy/security review, and clinical governance.

## Architecture

```text
Browser dashboard / versioned HTTP API
                  |
                  v
          FastAPI request guard
                  |
          +-------+--------+
          |                |
          v                v
    Study metadata     Bounded image upload
       (SQLite)              |
                             v
                  Format-specific decoder
                 PNG/JPEG/TIFF/DICOM/NIfTI
                             |
                             v
                     NumPy feature pipeline
                             |
                             v
                    Derived result record
                         (SQLite)

         Source image bytes are not persisted
```

- `src/mirage/api.py`: FastAPI routes, upload limits, and safe response shaping.
- `src/mirage/imaging.py`: format decoders, dimensionality checks, and feature extraction.
- `src/mirage/config.py`: validated runtime limits and database path.
- `src/mirage/storage.py`: schema-versioned SQLite repository for study metadata and derived results.
- `src/mirage/static/`: responsive browser application.
- `scripts/manage_database.py`: verified SQLite backup and restore utility.
- `docs/`: API, user, architecture, database, security, and deployment guidance.
- `tests/`: imaging, storage, API, configuration, and backup/restore regression tests.

## Privacy and security

- The application does not persist source images. Multipart uploads are closed after being read; NIfTI decoding uses a temporary file which is removed after loading. Derived feature values and study names/descriptions are persisted in SQLite for the research workspace.
- DICOM parsing uses the pixel data and a constrained modality code for its result. Patient name, ID, birth date, institution, and other identifying fields are not returned or persisted.
- Request filenames are not echoed in API responses or application logs.
- The raw multipart body is capped before Starlette parses it, malformed/duplicated `Content-Length` headers are rejected, and file/voxel limits are enforced again at the analysis boundary. Raster decompression-bomb warnings are treated as errors.
- Image decoding and numerical analysis are bounded by a per-process capacity limiter and executed in worker threads rather than on the asynchronous event loop.
- Normal API responses and middleware-generated ingress rejections receive a generated correlation ID. Request logs contain only method, fixed route path, status, and duration; request bodies, query strings, filenames, and DICOM metadata are not logged.
- `.dockerignore` excludes local secrets, image files, medical-image formats, data/upload directories, Git metadata, and development artifacts from the Docker build context.
- The service is a single-workspace application without user identity, authentication, authorization, tenant isolation, identified-user audit trails, encryption-at-rest, or clinical data retention controls. Keep it on localhost or behind an approved security boundary. Study descriptions are user-entered text; do not enter patient identifiers. See [docs/SECURITY.md](docs/SECURITY.md), [docs/DATABASE.md](docs/DATABASE.md), and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the explicit boundaries.
- **Temporary Pillow advisory exception:** CVE-2026-137940 affects explicit `PIL.ImageMath` integer division/modulo on mode-I TIFF data. MIRAGE does not import or call `PIL.ImageMath`. The current upstream advisory lists no patched release; CI excludes only this CVE from `pip-audit` and continues checking every other dependency. Remove the exception when Pillow publishes a fix.
- Do not upload identifiable patient information to an unapproved environment.

## Further documentation

- [Authentication and roles](docs/AUTHENTICATION.md)
- [User guide](docs/USER_GUIDE.md)
- [API reference](docs/API.md)
- [Database and lifecycle](docs/DATABASE.md)
- [Deployment, backup and restore](docs/DEPLOYMENT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Security and privacy boundary](docs/SECURITY.md)

## Troubleshooting

- **`dependency_missing`**: reinstall the pinned dependency ranges with `python -m pip install -r requirements.txt`.
- **`unsupported_format`**: use a PNG, JPEG, TIFF, DICOM (`.dcm`), or NIfTI (`.nii`/`.nii.gz`) file.
- **`image_too_large` / `upload_too_large`**: use a smaller image or adjust configured limits after reviewing available memory.
- **`invalid_dicom`**: check that the file contains image pixel data and that its transfer syntax is supported by the installed pydicom decoder stack.
- **`invalid_nifti`**: verify that the file is a valid NIfTI-1 or NIfTI-2 image.
- **Port already in use**: select another port in the Uvicorn command and update the local Compose port mapping if needed.

## License

No license has been granted by this repository. All rights are reserved unless the repository owner adds an explicit license.
