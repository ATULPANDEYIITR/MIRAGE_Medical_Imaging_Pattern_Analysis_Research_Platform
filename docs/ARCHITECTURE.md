# MIRAGE architecture and execution model

## Scope

MIRAGE is a research utility for deterministic, descriptive image statistics. It is not a medical device and does not produce diagnoses, screening decisions, triage advice, monitoring, or treatment recommendations. It has no user accounts, study database, or source-image persistence layer.

## Request path

1. The ASGI middleware assigns a server-generated request ID and adds security headers to HTTP responses.
2. For `POST /api/v1/analyze`, the middleware validates that at most one syntactically valid `Content-Length` header is present and bounds the raw multipart request before Starlette parses it.
3. The route acquires a process-local analysis capacity token before reading the upload. It reads at most the configured file-byte limit plus one byte and closes the upload in a `finally` block.
4. The decode and feature-extraction pipeline executes through AnyIO's worker-thread facility. The event loop remains available for other requests while CPU-heavy decoding and NumPy calculations run.
5. The image decoder applies format and dimensionality checks before materializing decoded pixels. NIfTI uses a temporary directory; the application does not persist uploaded source images.
6. The API returns summary features and a research-use notice. It does not return the submitted filename or patient-identifying DICOM attributes.

## Resource controls

- `MIRAGE_MAX_UPLOAD_BYTES`: maximum image payload, default 25 MiB.
- `MIRAGE_MAX_VOXELS`: maximum decoded pixel/voxel count, default 10,000,000.
- `MIRAGE_MAX_CONCURRENT_ANALYSES`: number of requests per application process allowed to read/decode/analyze at once, default 2.
- The raw multipart request bound allows a fixed 64 KiB envelope above the configured file-byte limit.
- The analysis capacity limiter is process-local. A multi-worker deployment has one independent limiter per worker process.

## Module boundaries

- `src/mirage/api.py`: HTTP routes, ingress limits, request IDs, safe logging, and worker dispatch.
- `src/mirage/config.py`: validated environment-based runtime limits.
- `src/mirage/imaging.py`: format decoding, dimensionality checks, and numerical features.
- `tests/`: API, configuration, and imaging regression tests.

## Operational boundary

The current service does not implement authentication, authorization, tenant isolation, audit trails, encryption-at-rest, persistent study management, or clinical validation. Docker Compose binds to loopback, and the container runs as a non-root user with a read-only application filesystem. These controls do not make an unauthenticated service suitable for internet exposure or real patient data.
