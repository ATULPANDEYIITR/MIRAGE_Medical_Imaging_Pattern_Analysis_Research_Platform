# Security and privacy boundary

## Implemented controls

- Bounded raw multipart request bodies, uploaded file bytes, and decoded pixel/voxel counts.
- Strict rejection of duplicated or malformed `Content-Length` headers on the analysis route.
- Pillow decompression-bomb warnings are treated as errors by the raster decoder.
- Uploads are transient; NIfTI temporary files are created in a managed temporary directory and removed after loading.
- Source image bytes, source pixels, submitted filenames, and patient-identifying DICOM attributes are not persisted or returned.
- Derived numeric feature values and study names/descriptions are persisted in SQLite. Do not put direct patient identifiers in study metadata.
- Parameterized SQL, foreign-key enforcement, short-lived connections, busy timeouts, WAL, and schema-version checks are used by the SQLite repository.
- Analysis concurrency is bounded per application process, and decode/feature extraction runs outside the event loop.
- Server-generated `X-Request-ID` response headers and key-value request logs support operational correlation. Logs omit query strings, request bodies, filenames, and image metadata.
- The browser application uses same-origin requests, a restrictive Content Security Policy for its static assets, and DOM `textContent` for user-entered study values.
- Docker build contexts exclude common local secrets, imaging files, local data directories, Git metadata, backups, and development artifacts.
- Docker Compose binds to loopback and uses a non-root user, read-only root filesystem, a persistent database volume, dropped capabilities, and `no-new-privileges`.
- The database backup/restore tool uses SQLite's online backup API and verifies the destination with `PRAGMA integrity_check`.
- User passwords are hashed with Argon2id. Raw session and CSRF tokens are never stored in SQLite; SHA-256 token hashes are stored for session lookup and revocation.
- The session cookie is HttpOnly and SameSite=Lax. State-changing authenticated requests require a CSRF cookie/header match plus a database hash check.
- Login attempts are throttled by normalized username hash. The API uses a generic invalid-credentials response and a dummy Argon2 hash for unknown usernames.
- Administrator/researcher/viewer roles are enforced in API dependencies; viewers cannot mutate research records and only administrators can manage users or read the authentication audit list.
- The last active administrator cannot be demoted or disabled. Disabling a user revokes its sessions; password changes revoke all sessions for that account.
- Account, authentication, study-creation/status, analysis-creation, and CSV-export events are stored in SQLite with the authenticated actor and request ID. Research event details omit source filenames and pixel content. Administrators can review the recent events in the dashboard. This is not a tamper-resistant or externally administered institutional audit service.

- A database schema newer than the running application is rejected with a safe readiness error; MIRAGE does not downgrade or recreate the database automatically.

## Not implemented

The service provides local user identity and role-based authorization for a single workspace. It does not provide SSO/OIDC/SAML, MFA, tenant isolation, TLS termination, encryption-at-rest, retention policies, tamper-resistant centralized logs, or clinical governance. The dashboard and APIs are available to any process that can reach the loopback listener. Keep the service local or put it behind an institution-approved identity-aware gateway and network boundary before shared access.

No clinical validation, diagnostic model, or device-quality certification is provided. Do not use this system for diagnosis, screening, triage, monitoring, or treatment decisions.

## Data handling and backups

- Source images are processed transiently; derived results and study metadata remain in the SQLite database until the database is deleted.
- The database and exported CSV files may contain sensitive research information. On POSIX systems, MIRAGE sets the SQLite database and created backup files to owner-only mode (0600) and requests mode 0700 for newly created database directories. Existing directory permissions are not changed. On Windows, inherited NTFS ACLs apply and must be reviewed separately. Protect off-host backups.
- SQLite backup must use the provided tool or the SQLite backup API. Do not copy the live database file using ordinary file-copy tools while WAL may be active.
- Backup files are not encrypted by MIRAGE. Protect them using the storage and key-management controls approved for the environment.
- Study descriptions are free text. User warnings are provided, but the software cannot reliably detect every identifying string. Use coded research metadata only.

## Pillow advisory exception

The dependency audit currently ignores only CVE-2026-137940 because the upstream GitHub advisory lists no patched release. The issue concerns explicit `PIL.ImageMath` integer division/modulo on crafted mode-I TIFF pixels. MIRAGE does not import or call `PIL.ImageMath`. This is a scoped exposure assessment, not a claim that the dependency is patched or that the entire service is vulnerability-free. Remove the exception only after a patched Pillow release is available and the audit passes without it.

## Safe-use requirements

- Do not expose the unauthenticated service directly to the public internet.
- Do not submit identifiable patient data to an environment that has not been approved for that data.
- Keep upload, voxel, and concurrency limits appropriate for the memory and CPU available to the service.
- Protect the database volume, CSV exports, and database backups as research data.
- Re-run dependency audits and review the upstream Pillow advisory when maintaining the dependency constraints.
