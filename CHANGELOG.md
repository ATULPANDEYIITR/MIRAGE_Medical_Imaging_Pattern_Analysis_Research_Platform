# Changelog

## 0.1.0 - 2026-12-23

- Replace the initialization scaffold with a research-only medical image analysis API.
- Add bounded PNG, JPEG, TIFF, DICOM, and NIfTI decoding paths.
- Add deterministic intensity, entropy, gradient, and 2D Laplacian-variance features.
- Add API health/capability endpoints, upload validation, and non-persistence defaults.
- Add unit/API tests, GitHub Actions CI, Dependabot, Docker, and local-only Compose configuration.
- Add a Python 3.11/3.12/3.13 CI matrix with Ruff, coverage-enforced tests, wheel build, and bytecode compilation.
- Use \`httpx2\` for the Starlette test client instead of its deprecated \`httpx\` fallback.
