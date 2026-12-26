# MIRAGE implementation plan

## Definition of done

- [x] Define a research-only scope and explicitly exclude diagnosis, screening, triage, monitoring, and treatment recommendations.
- [x] Provide versioned FastAPI health, capability, and image-analysis endpoints.
- [x] Support PNG/JPEG, multi-page TIFF stacks, DICOM, and NIfTI decoding.
- [x] Enforce raw multipart request-body, uploaded file, dimension, frame, and decoded-pixel limits.
- [x] Compute deterministic intensity statistics, entropy, gradient magnitude, and 2D Laplacian variance.
- [x] Avoid persisting source images and avoid returning filenames or patient-identifying DICOM attributes.
- [x] Add regression coverage for input errors, image limits, DICOM/NIfTI decode paths, TIFF stacks, singleton-axis gradients, and temporary-file cleanup when streamed multipart uploads are rejected.
- [x] Pass GitHub Actions on Python 3.11, 3.12, and 3.13. Run 51235282123 passed all five jobs with 41 tests and 95.97% coverage per Python worker.
- [x] Build the Python wheel and compile the project in each Python matrix worker.
- [x] Build and run the Compose container in GitHub Actions; verify health/capabilities, non-root UID 10001, read-only application filesystem, writable /tmp, and clean shutdown.
- [x] Add resolved dependency auditing with a single documented exception for CVE-2026-137940, which currently has no released Pillow fix and requires ImageMath operations not used by this application.
- [x] Document setup, API use, configuration, feature interpretation, limitations, privacy, and deployment constraints.
- [x] Offload image decoding and feature extraction to AnyIO worker threads rather than blocking the ASGI event loop.
- [x] Bound concurrent upload/decode/analysis work per process with a validated `MIRAGE_MAX_CONCURRENT_ANALYSES` setting and capability disclosure.
- [x] Reject malformed, non-ASCII, and duplicated `Content-Length` headers before multipart parsing.
- [x] Add generated request IDs and payload-free key-value request logging.
- [x] Exclude local secrets, medical-image data, user data, Git metadata, and development artifacts from Docker build context.
- [x] Validate the upgrade branch in GitHub Actions run 51909083923: all five jobs passed; each Python 3.11/3.12/3.13 job passed 51 tests at 96.98% coverage; Ruff, wheel, compile, dependency audit, and Docker smoke checks passed.
- [x] Open PR #7 from `upgrade/mirage-research-workspace-final` for review; changes remain isolated from `main` and are not merged.
- [x] Add a responsive browser research dashboard for study organization, image analysis, saved-result browsing, and CSV export.
- [x] Add SQLite study/result persistence with schema versioning, indexed queries, pagination, and active/archived study state.
- [x] Persist derived features and technical metadata without persisting original image bytes or source pixel arrays.
- [x] Add database readiness checks, persistent Docker volume, and verified SQLite backup/restore utility.
- [x] Add API, database, user, and deployment documentation and database integration tests.
- [x] Add SQLite, responsive research dashboard, study lifecycle, analysis history, bounded CSV export, named-volume persistence, backup/restore utility, and deployment runbook.
- [x] Add CSV formula neutralization and POSIX database/backup file permission hardening.
- [x] Add local account authentication, Argon2id password hashes, server-side sessions, CSRF validation, login throttling, admin/researcher/viewer RBAC, first-admin bootstrap CLI, account management, last-admin protection, and authentication audit events.
- [x] Add sign-in UI and admin user-management panel; adapt CI container workflow to bootstrap and authenticate before protected API checks.
- [x] Add authenticated audit events for study creation/status changes, completed analyses, and CSV exports; expose recent activity to administrators.
- [x] Return a safe `503 database_schema_unsupported` response for every API route when the stored database schema is newer than the running application.
- [ ] Complete a fresh local clone test and a green CI run for the latest authentication/RBAC, backup/restore, CSV safety, file-permission, and container-persistence changes.
- [ ] Complete tenant isolation, external SSO/OIDC and MFA, and institution-grade immutable audit export before any multi-organization deployment.
- [ ] Complete an independent security, privacy, clinical-governance, and performance review before any real patient data or public deployment.
- [ ] Create the requested backup/release tags. The connected GitHub actions expose branch updates but not tag creation.

## Milestones

1. **Core analysis pipeline:** bounded image decoding, feature extraction, API responses, and error handling. Implemented.
2. **Research workspace:** browser dashboard, SQLite studies/results, archive lifecycle, history, and CSV exports. Implemented; expanded-workspace CI passed on the integration commit.
3. **Quality and operations:** async processing, request hardening, database backup/restore, file permissions, Docker persistence, and CI automation. Implemented; newest follow-up CI still pending.
4. **Release readiness:** fresh local clone, exact-head CI, deployment target, identity/access-control integration, and independent security/privacy/clinical review remain outstanding.

## Design decisions

- The platform is a research utility, not a medical device or clinical decision-support system.
- Source uploads are processed in memory or temporary storage; source images are not persisted by the application.
- Only technical fields such as dimensions, format, features, and a constrained DICOM modality code are returned.
- The current scope contains a single-workspace study database and result history, but no account system, multi-tenant isolation, model training, segmentation, or diagnostic classifier.
- Compose binds to loopback and runs with a non-root user, read-only root filesystem, dropped Linux capabilities, a persistent SQLite volume, and a temporary writable /tmp.
- Gradients are in array-index units. DICOM pixel spacing and NIfTI affine spacing/orientation are not applied.
- The test client uses httpx2, the supported transport for the current Starlette release.

## Release constraints

MIRAGE is a local single-workspace research app, not a public or clinical deployment. It has no authentication, authorization, tenant isolation, identified-user audit trail, or clinical validation. No production target or credentials were supplied. The pip-audit job temporarily ignores only CVE-2026-137940; remove that exception when a fixed Pillow release is available.
