# MIRAGE architecture and execution model

## Scope

MIRAGE is a single-workspace research utility for deterministic, descriptive image statistics. It is not a medical device and does not produce diagnoses, screening decisions, triage advice, monitoring, or treatment recommendations. The application stores research-study metadata and derived numerical results in SQLite; it does not persist uploaded source images or pixel data.

## Components

- Browser dashboard: plain HTML, CSS, and JavaScript served by FastAPI from `src/mirage/static/`.
- HTTP/API layer: FastAPI routes, input schemas, response shaping, ingress limits, request IDs, and security headers.
- Image pipeline: Pillow, pydicom, nibabel, and NumPy, with bounded decode and deterministic descriptive features.
- Persistence: `ResearchStore` in `src/mirage/storage.py`, backed by SQLite with foreign keys, WAL, indexes, and forward schema migrations.
- Identity: Argon2id password hashing, opaque server-side sessions, CSRF tokens, account lockouts, and API-level role checks.
- Operations: Docker Compose, a persistent named volume, non-root container, readiness check, and SQLite backup/restore CLI.

## Analysis request path

1. The ASGI middleware assigns a server-generated request ID and adds security headers to HTTP responses.
2. For `POST /api/v1/analyze`, the middleware validates that at most one syntactically valid `Content-Length` header is present and bounds the raw multipart request before Starlette parses it.
3. The route checks an optional active study, acquires a process-local analysis capacity token, reads at most the configured file-byte limit plus one byte, and closes the upload in a `finally` block.
4. Decode and feature extraction execute through AnyIO worker threads. The event loop remains available for other requests while CPU-heavy decoding and NumPy calculations run.
5. The decoder validates format and dimensionality before materializing pixels. NIfTI uses a temporary directory.
6. The resulting technical format, constrained modality, timestamp, study link, and derived feature values are saved transactionally in SQLite. Source bytes, source pixels, and submitted filenames are not stored.
7. The API returns the summary features and a research-use notice.

## Study and result lifecycle

- Studies have active or archived states. Archived studies cannot receive new analyses and can be reopened.
- Study and analysis listings support bounded pagination; study listing supports text search and status filtering.
- Results can be exported to CSV, up to 10,000 rows per request.
- Database schema version 2 is tracked using SQLite `PRAGMA user_version`; migration from version 1 adds users, sessions, audit events, and login-throttling tables without discarding studies or analyses. Future changes require explicit forward migrations.

## Resource controls

- `MIRAGE_MAX_UPLOAD_BYTES`: maximum image payload, default 25 MiB.
- `MIRAGE_MAX_VOXELS`: maximum decoded pixel/voxel count, default 10,000,000.
- `MIRAGE_MAX_CONCURRENT_ANALYSES`: number of requests per application process allowed to read/decode/analyze at once, default 2.
- `MIRAGE_DATABASE_PATH`: persistent SQLite file path, default `data/mirage.sqlite3`; Docker Compose uses `/var/lib/mirage/mirage.sqlite3`.
- The raw multipart request bound allows a fixed 64 KiB envelope above the configured file-byte limit.
- The analysis capacity limiter is process-local. A multi-worker deployment has one independent limiter per worker process.

## Authentication and authorization

- The first administrator is provisioned through `scripts/manage_users.py`; no public bootstrap endpoint exists.
- Password hashes use Argon2id. Opaque session tokens are generated with a cryptographically secure random generator and only their SHA-256 hashes are stored in SQLite.
- The browser session cookie is HttpOnly. A separate CSRF cookie is echoed in the `X-MIRAGE-CSRF` header for all mutating authenticated requests.
- Role checks are applied by FastAPI dependencies: administrators manage users and audit events; administrators and researchers can mutate research records; viewers have read-only access.
- Disabled users cannot establish sessions; disabling an account and changing its password revoke active sessions.
- The database records login, logout, password change, bootstrap and user-management audit events. This is not an immutable enterprise audit system.

## Module boundaries

- `src/mirage/api.py`: web UI route, API routes, ingress limits, request IDs, safe logging, and worker dispatch.
- `src/mirage/config.py`: validated runtime, session, login-throttle, cookie, and storage settings.
- `src/mirage/security.py`: password hashing, account-input checks, and opaque-token helpers.
- `src/mirage/imaging.py`: format decoding, dimensionality checks, and numerical features.
- `src/mirage/storage.py`: SQLite schema initialization, transactions, queries, pagination, and dashboard summaries.
- `src/mirage/static/`: browser application assets.
- `scripts/manage_database.py`: verified SQLite backup/restore utility.
- `tests/`: imaging, persistence, API, configuration, and backup/restore regression tests.

## Operational boundary

The current service does not implement authentication, authorization, tenant isolation, identified-user audit trails, encryption-at-rest, or clinical validation. Docker Compose binds to loopback and runs as a non-root user with a read-only application filesystem and a dedicated persistent database volume. These controls do not make an unauthenticated service suitable for internet exposure or real patient data.
