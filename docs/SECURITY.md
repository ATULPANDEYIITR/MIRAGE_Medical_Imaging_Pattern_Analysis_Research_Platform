# Security and privacy boundary

## Implemented controls

- Bounded raw multipart request bodies, uploaded file bytes, and decoded pixel/voxel counts.
- Strict rejection of duplicated or malformed `Content-Length` headers on the analysis route.
- Pillow decompression-bomb warnings are treated as errors by the raster decoder.
- Uploads are transient; NIfTI temporary files are created in a managed temporary directory.
- Submitted filenames and patient-identifying DICOM metadata are not returned by the API.
- Analysis concurrency is bounded per application process, and decode/feature extraction runs outside the event loop.
- Server-generated `X-Request-ID` response headers and key-value request logs support operational correlation. Logs omit query strings, request bodies, filenames, and image metadata.
- Docker build contexts exclude common local secrets, imaging files, local data directories, Git metadata, and development artifacts.
- Docker Compose binds to loopback and uses a non-root user, read-only root filesystem, dropped capabilities, and `no-new-privileges`.

## Not implemented

The service does not provide authentication, authorization, tenant isolation, transport TLS termination, audit trails for identified users, encryption-at-rest, retention controls, backups, or clinical governance. Deployments beyond localhost require an institution-approved security architecture in front of the service and a separate privacy and clinical review.

## Pillow advisory exception

The dependency audit currently ignores only CVE-2026-137940 because the upstream GitHub advisory lists no patched release. The issue concerns explicit `PIL.ImageMath` integer division/modulo on crafted mode-I TIFF pixels. MIRAGE does not import or call `PIL.ImageMath`. This is a scoped exposure assessment, not a claim that the dependency is patched or that the entire service is vulnerability-free. Remove the exception only after a patched Pillow release is available and the audit passes without it.

## Safe-use requirements

- Do not expose the unauthenticated service directly to the public internet.
- Do not submit identifiable patient data to an environment that has not been approved for that data.
- Keep the image-size and voxel limits appropriate for the memory available to the service.
- Re-run dependency audits and review the upstream Pillow advisory when maintaining the dependency constraints.
