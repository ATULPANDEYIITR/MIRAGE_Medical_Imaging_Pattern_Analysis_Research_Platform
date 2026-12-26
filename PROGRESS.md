# MIRAGE progress

## Current repository state

- Default branch: `main`; it remains unchanged at `552015f9ab909c7109c355fa4627eba127992c3a`.
- Original source history is preserved on `backup-before-agent`.
- Active delivery branch: `upgrade/mirage-research-workspace-final`.
- Pull request: [#7 — Build the MIRAGE research workspace and deployment workflow](https://github.com/ATULPANDEYIITR/MIRAGE_Medical_Imaging_Pattern_Analysis_Research_Platform/pull/7). Open and not merged; all work remains isolated from `main`.
- The earlier incremental branch `upgrade/async-analysis-request-hardening` is preserved as development history; its duplicate PR is superseded by PR #7.
- Current product scope: responsive single-workspace dashboard, image analysis, SQLite study/result history, CSV export, persistent Compose volume, and verified backup/restore utility.
- Last full passing CI for the expanded workspace integration: [run 51912240456](https://github.com/ATULPANDEYIITR/MIRAGE_Medical_Imaging_Pattern_Analysis_Research_Platform/actions/runs/51912240456), commit `f181d159149542222fbaf77cdb26cfac2beb059e`. All five jobs passed; each Python 3.11/3.12/3.13 job ran 71 tests with 94.17% coverage and passed Ruff, wheel build, and compilation.
- Changes after that run added backup/restore, CSV and file-permission hardening, local authentication/RBAC, account management, user-attributed research audit events, and schema migration. The exact current commit requires a green GitHub Actions run before this latest revision can be treated as fully validated. Earlier runs caught Ruff formatting/import issues; the latest fixes are included in the queued current-head run.

## Current implementation

- Moved image decoding and feature extraction into AnyIO worker threads; bounded per-process analysis concurrency.
- Added strict malformed/duplicate `Content-Length` rejection, response request IDs, security headers, and payload-free request logs.
- Added a browser dashboard with workspace metrics, create/search/select/archive/reopen studies, image upload analysis, result display, history pagination, and CSV export.
- Added SQLite study and derived-result persistence. Source image bytes, source pixels, submitted filenames, and patient-identifying DICOM fields are not saved.
- Added database readiness, a persistent named Docker volume, schema version tracking, indexes, and API error handling for database failures.
- Added an online SQLite backup/restore utility, integrity checks, POSIX owner-only database/backup permissions, and CSV spreadsheet-formula neutralization for study names.
- Added restrictive static asset CSP, keyboard access to the upload selector, and updated API/database/user/deployment/security documentation.
- Added schema-v2 authentication migration, Argon2id accounts, opaque server-side sessions, CSRF validation, login throttling, role-based API dependencies, administrator bootstrap CLI, account-management APIs, password-change session revocation, and authentication audit events.
- Added user-attributed audit events for study creation/status changes, completed analyses, and CSV exports, with request IDs and minimal technical metadata.
- Added login UI, role-aware browser controls, administrator user-management panel, and a Recent Activity table for administrators.
- Added regression tests for schema-v1 migration, first-admin protection, disabled sessions, CSRF, login throttling, role permissions, research-operation audit attribution, and unsupported schema readiness.
- Added a Docker smoke workflow for dashboard endpoints, readiness, backup creation, non-root identity, filesystem restrictions, and persistence across service restart.

## Completed

- Replaced the minimal initialization scaffold with a research-only FastAPI imaging analysis service.
- Implemented health, capability, and analysis endpoints.
- Added PNG/JPEG, multi-page TIFF stack, DICOM, and NIfTI decoding.
- Added deterministic intensity range/mean/standard deviation, histogram entropy, nonzero fraction, gradient magnitude, and 2D Laplacian variance.
- Added raw multipart body guard before form parsing, file-byte limit, decoded-pixel/frame checks, and safe HTTP errors.
- Added transient upload processing. Source image files are not stored, and filenames or patient-identifying DICOM tags are not returned.
- Added regressions for malformed inputs, extreme values, DICOM/NIfTI decoding, TIFF stacks, singleton-axis gradients, raw-body request limits, and cleanup of partially spooled files on streamed multipart rejection.
- Added pyproject.toml, pinned dependency ranges, .env.example, .gitignore, Dockerfile, localhost-only Compose, README, PLAN, and CHANGELOG.
- Added Python 3.11/3.12/3.13 CI with Ruff, 80% coverage gate, wheel build, and bytecode compilation.
- Added a resolved dependency audit and Docker Compose runtime/security smoke test.
- Final hosted run 51235282123 passed:
  - Python 3.11: 41 passed, 95.97% coverage; Ruff, wheel, and compile passed.
  - Python 3.12: 40 passed, 95.93% coverage; Ruff, wheel, and compile passed.
  - Python 3.13: 40 passed, 95.93% coverage; Ruff, wheel, and compile passed.
  - Docker Compose: configuration, build, service health/capabilities, UID 10001, read-only /app, writable /tmp, and shutdown all passed.
  - Dependency audit: passed with one ignored advisory, CVE-2026-137940; no other known vulnerabilities found.
- Updated Pillow to >=13.0.0,<14.0 after identifying important decoder fixes in earlier versions. The shared-runtime Pillow/moviepy conflict was not allowed to dictate project dependencies.
- Updated development minimums to the versions exercised by CI: pytest 9.2.0, pytest-cov 7.1.0, and Ruff 0.17.8.
- Changed the test client from deprecated httpx fallback to httpx2.
- Preserved the original repository commit on the backup-before-agent branch.

## Baseline

- Original repository contained only a minimal main.py, one-line README, empty dependency file, empty package initializer, and a test that always passed.
- No CI workflow, open issues, or pull requests existed at initial inspection; main was not protected.
- No application or deployment target was configured initially.

## Security notes

- CVE-2026-137940 concerns PIL.ImageMath integer divide/modulo on crafted mode-I TIFF data. MIRAGE does not import or invoke PIL.ImageMath.
- GitHub's reviewed advisory currently lists no released patched version. The CI audit therefore excludes only this CVE and reports all other dependency vulnerabilities. The exclusion is documented in README.md and .github/workflows/ci.yml; remove it when a fixed Pillow release is available.
- The API has no authentication, authorization, tenant isolation, audit trail, encryption-at-rest, or clinical validation. Keep it local and do not use real patient data until independent institutional review and controls are added.

## Key commits

- f6ce4a3 — initial research platform.
- 2044663 — lint corrections.
- 672f4d9 — wheel build and Python CI matrix.
- b65118f — switch test client to httpx2.
- 82f7af0 — raw multipart body guard.
- 334136b — import ordering for hardened test suite.
- 1348570 — multi-page TIFF stacks and singleton-axis gradients.
- 6df035e — Pillow 13 and current development tool minimums.
- 9bfdc4e — dependency audit and Docker Compose smoke checks.
- b3ce6d7 — documented, narrow CVE exception for pip-audit.
- e7171ac — make oversized multipart rejection use Starlette's parser cleanup path.
- a980746 — fix test import order for the multipart cleanup regression.

## Pending / blockers

- A fresh local clone could not be run because this environment could not resolve github.com. Hosted GitHub Actions checkout works.
- The requested backup-before-agent tag and release tag were not created because the available GitHub actions expose branch updates but no tag creation. The original commit is preserved on the backup branch.
- No production deployment credentials or target were supplied. No public/live deployment was made.
- An independent security, privacy, performance, and clinical-governance review remains mandatory before any real patient data or public deployment.
- All five legacy Dependabot PRs are closed without merging. Their relevant dependency changes were applied directly to main and verified by the current pipeline.
