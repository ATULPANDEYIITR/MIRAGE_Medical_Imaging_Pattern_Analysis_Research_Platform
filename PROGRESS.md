# MIRAGE progress

## Completed

- Verified GitHub read/write/admin permissions and identified \`main\` as the default branch.
- Preserved the original commit \`8d6a0b2\` on the \`backup-before-agent\` branch; verified the branch points to that exact commit.
- Inspected the source, tests, configuration, commit history, branch protection, issues, pull requests, and workflow directory.
- Replaced the initialization scaffold with a research-only FastAPI image-analysis service and deterministic feature extraction.
- Added bounded PNG/JPEG/TIFF, DICOM, and NIfTI decoding paths, upload/voxel limits, safe errors, and non-persistence defaults.
- Added a raw-body ASGI guard that rejects oversized declared or streamed multipart request bodies before Starlette parses and spools the upload.
- Limited the endpoint read to the configured file-size ceiling plus one byte and retained a second file-size check.
- Added API/unit tests, project configuration, Python 3.11/3.12/3.13 CI, Dependabot, Dockerfile, localhost-only Compose, \`.env.example\`, \`.gitignore\`, README, PLAN, and CHANGELOG.
- Fixed Ruff findings identified by the first hosted run without disabling lint rules or relaxing tests.
- Replaced the deprecated \`httpx\` test-client fallback with \`httpx2\` in development requirements.
- Local verification after the upload-body guard: 33 tests passed, four optional real DICOM/NIfTI tests skipped because those packages are unavailable in the offline local runtime; measured local coverage was 94.05%.
- Local package wheel build, Python bytecode compilation, YAML parsing, whitespace checks, and secret-pattern scan passed.
- Local server smoke test passed for the health endpoint, capabilities endpoint, synthetic PNG analysis, and unsupported-upload rejection.
- GitHub-hosted CI on the pre-hardening tree (commit \`7a331c2\`) passed Python 3.11, 3.12, and 3.13. Each worker completed Ruff, 35 tests, wheel build, and compilation; coverage was 98.17%. This included real DICOM/NIfTI round-trip tests.
- Pushed Conventional Commits directly to \`main\`, including:
  - \`f6ce4a3\` feat: build research-only medical imaging analysis platform
  - \`2044663\` fix: resolve Ruff lint findings
  - \`672f4d9\` ci: verify wheel builds in the Python matrix
  - \`b65118f\` fix: use httpx2 for Starlette test client
  - \`82f7af0\` fix: limit multipart request bodies before parsing

## Baseline

- The original repository contained a minimal initialization \`main.py\`, a one-line README, an empty dependency file, an empty package initializer, and a test that always passed.
- No CI workflow or open issues/pull requests were present initially; \`main\` was not protected.
- The original repository had no runnable application or configured deployment target.

## Decisions

- Use a Python/FastAPI service because the existing repository is Python and the project name implies a programmatic research platform.
- Implement quantitative descriptive features only. No diagnosis, risk scoring, clinical recommendation, model claims, or patient database is included.
- Process uploads transiently; do not persist source images or expose submitted filenames or patient-identifying metadata.
- Keep container exposure on \`127.0.0.1\`; unauthenticated public deployment is not safe.
- Preserve the original state on a backup branch because the connected GitHub operations did not expose tag creation.
- Do not merge newly generated Dependabot pull requests without successful checks and compatibility review.

## Pending / blockers

- The complete hosted Python matrix passed on commit \`7a331c2\`, before the raw multipart request-body guard was added.
- The first hosted workflow after the request-body guard failed. A follow-up test cleanup was pushed, and the locally executed suite passes, but a green hosted rerun for the hardened tree is not confirmed here. Do not treat the pre-hardening green matrix as proof of the latest tree.
- A local fresh clone could not be performed because this execution runtime could not resolve \`github.com\`. Hosted GitHub Actions checkout succeeded.
- Docker is not installed in this execution runtime, so the Dockerfile and Compose runtime were not built/launched here.
- The requested \`backup-before-agent\` tag and a release tag were not created: available GitHub operations exposed branch updates but no tag-creation action. The original state is preserved on the verified backup branch instead.
- No production deployment credentials or target service were supplied. No live URL was deployed.
- The API does not provide authentication, authorization, tenant isolation, audit trails, or clinical validation. Independent security, privacy, performance, and clinical-governance review remains mandatory before real patient data or public deployment.
- Five Dependabot pull requests were generated. The legacy \`httpx\` update was auto-closed after replacing that package with \`httpx2\`; four other dependency PRs remain open. Their initial checks were against the earlier scaffold and they need rebase/update plus fresh checks before review.
