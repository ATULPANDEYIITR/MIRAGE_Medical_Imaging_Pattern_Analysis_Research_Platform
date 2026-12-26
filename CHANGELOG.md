# Changelog

## Unreleased

- Add Argon2id local accounts, opaque server-side sessions, CSRF validation, login throttling, and admin/researcher/viewer role enforcement.
- Add first-administrator bootstrap CLI, account management, last-admin protection, password-change session revocation, and account/authentication audit events.
- Add a login screen and administrator user-management panel to the browser workspace.
- Record authenticated study creation/status changes, completed analysis runs, and CSV exports with actor IDs, request IDs, and limited technical details; display recent activity for administrators.
- Return a consistent readiness/database error for unsupported future SQLite schema versions without changing the database.

- Neutralize spreadsheet-formula prefixes in user-controlled CSV study-name fields.
- Restrict SQLite database and generated backup file modes on POSIX hosts; document Windows ACL requirements.
- Improve keyboard access to the image-file selector and exercise dashboard, database readiness, backup, and restart persistence in the container workflow.

- Add a responsive browser research workspace with study create/search/archive/reopen controls, image analysis, saved-result browsing, pagination, and CSV export.
- Add a schema-versioned SQLite store for study metadata and derived feature results; original image files and pixels remain transient.
- Add database readiness checks, persistent Docker volume configuration, and a consistent verified SQLite backup/restore CLI.
- Add database, API, user, security, and deployment documentation and integration tests.

- Execute image decoding and feature extraction in AnyIO worker threads to keep CPU-heavy processing off the asynchronous request loop.
- Add a configurable per-process concurrency limit for uploads and analyses.
- Reject malformed or duplicated `Content-Length` headers on image-analysis requests.
- Add server-generated request IDs, safe key-value request logging, and response correlation headers.
- Add a Docker build-context denylist for local secrets, medical-image files, user data, Git metadata, and development artifacts.
- Document the updated processing architecture, resource limits, and security boundary.

## 0.1.0 - 2026-12-23

- Replace the initialization scaffold with a research-only medical image analysis API.
- Add bounded PNG, JPEG, multi-page TIFF, DICOM, and NIfTI decoding paths.
- Add deterministic intensity, entropy, gradient, and 2D Laplacian-variance features.
- Add API health/capability endpoints, upload validation, and non-persistence defaults.
- Add raw multipart request-body protection ahead of form parsing and close parser-spooled files when an oversized streamed request is rejected.
- Add API/unit tests for raster, DICOM, NIfTI, TIFF stack, invalid input, and upload-limit cases.
- Add a Python 3.11/3.12/3.13 CI matrix with Ruff, coverage-enforced tests, wheel build, and bytecode compilation.
- Add resolved dependency auditing and Docker Compose runtime/security smoke tests.
- Use httpx2 for the Starlette test client instead of its deprecated httpx fallback.
- Require Pillow >=13.0.0,<14.0 for current JPEG/TIFF decoder fixes.
- Raise minimum pytest, pytest-cov, and Ruff versions to the versions exercised by CI.
- Document the temporary, narrowly scoped pip-audit exception for CVE-2026-137940; remove it when a fixed Pillow release is available.
