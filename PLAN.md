# MIRAGE implementation plan

## Definition of done

- [x] Establish a research-only scope and explicitly exclude diagnosis or treatment recommendations.
- [x] Provide a versioned HTTP API with health and capability endpoints.
- [x] Accept bounded PNG, JPEG, and TIFF uploads; support DICOM and NIfTI through dedicated libraries.
- [x] Validate formats, dimensions, empty data, and upload/voxel limits before analysis.
- [x] Compute deterministic intensity, entropy, gradient, and 2D sharpness summaries.
- [x] Avoid persisting uploaded source images and avoid returning filenames or patient-identifying metadata.
- [x] Add unit and API tests for core flows and failure cases; local coverage was approximately 95%.
- [x] Add CI, dependency update configuration, container build configuration, and local-only Compose exposure.
- [x] Document setup, API use, configuration, limitations, and safe deployment.
- [x] Run GitHub-hosted CI on Python 3.11, 3.12, and 3.13, including lint, tests, wheel build, and compilation. Final run \`51231733784\` passed on commit \`7a331c2\`.
- [x] Validate real DICOM and NIfTI fixtures in the hosted CI environment. All 35 tests passed on each Python version; measured coverage was 98.17%.
- [x] Fix lint findings and replace the deprecated Starlette \`httpx\` fallback with \`httpx2\`.
- [ ] Repeat the README-only fresh-clone workflow in a local clone. This runtime could not resolve \`github.com\`; hosted GitHub Actions checkout succeeded.
- [ ] Run a Docker image build and container smoke test. Docker is not installed in this execution runtime.
- [ ] Complete an independent security, privacy, clinical-governance, and performance review before any real patient data or public deployment.
- [ ] Create backup and release tags. The connected GitHub actions do not expose tag creation.

## Milestones

1. **Core pipeline:** bounded decoding, feature extraction, API responses, and error handling. Implemented.
2. **Quality controls:** unit/API tests, linting, coverage gate, and security defaults. Implemented and green in CI.
3. **Delivery:** CI, dependency automation, wheel build, container configuration, and localhost-only Compose configuration. Implemented; Docker runtime verification remains pending.
4. **Operational readiness:** independent review, Docker runtime verification, local fresh-clone replay, and Git tags remain open release gates.

## Design decisions

- The platform is a research utility, not a medical device or clinical decision-support system.
- Source uploads are processed in memory or temporary storage and are not persisted by the application.
- Only safe technical fields such as image dimensions, format, and a constrained DICOM modality code are returned.
- There is no account system, study database, model training, segmentation, or diagnostic classifier in the initial scope.
- The Compose port binds to loopback. Public exposure requires authentication, authorization, TLS, audit controls, privacy review, and institutional approval.
- The test client uses \`httpx2\`, the supported transport for current Starlette releases, instead of the deprecated \`httpx\` fallback.

## Release constraints

The repository can be run locally or through the localhost-only container profile. It is not ready for public or clinical deployment: it has no authentication, authorization, tenant isolation, audit logging, or clinical validation. No production target or credentials were supplied.
