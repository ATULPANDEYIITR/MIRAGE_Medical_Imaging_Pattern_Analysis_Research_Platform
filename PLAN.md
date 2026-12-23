# MIRAGE implementation plan

## Definition of done

- [x] Establish a research-only scope and explicitly exclude diagnosis or treatment recommendations.
- [x] Provide a versioned HTTP API with health and capability endpoints.
- [x] Accept bounded PNG, JPEG, and TIFF uploads; support DICOM and NIfTI through dedicated libraries.
- [x] Validate formats, dimensions, empty data, and upload/voxel limits before analysis.
- [x] Compute deterministic intensity, entropy, gradient, and 2D sharpness summaries.
- [x] Avoid persisting uploaded source images and avoid returning filenames or patient-identifying metadata.
- [x] Add unit and API tests for core flows and failure cases; local coverage was approximately 95%.
- [x] Add CI, dependency update configuration, container build, and local-only Compose exposure.
- [x] Document setup, API use, configuration, limitations, and safe deployment.
- [x] Validate real DICOM and NIfTI fixtures in GitHub-hosted Python 3.12 CI: 35 tests passed with 98.17% coverage on commit \`18b2272\`.
- [x] Fix the Ruff findings found by the first hosted run; the subsequent Python 3.12 lint, tests, and compile steps passed.
- [ ] Confirm the complete Python 3.11, 3.12, and 3.13 matrix, including the wheel-build step, on the final dependency set. The current run is queued on GitHub Actions.
- [ ] Repeat the README-only fresh-clone workflow in a local clone. This execution environment could not resolve \`github.com\`; GitHub Actions checkout succeeded.
- [ ] Complete an independent security, privacy, clinical-governance, and performance review before any real patient data or public deployment.

## Milestones

1. **Core pipeline:** bounded decoding, feature extraction, API responses, and error handling. Implemented.
2. **Quality controls:** tests, linting, type-safe boundaries, and security defaults. Implemented; final matrix rerun pending.
3. **Delivery:** CI, dependency automation, container, and localhost-only Compose configuration. Configuration implemented; hosted wheel/matrix run pending.
4. **Operational readiness:** independent security, privacy, performance, and clinical-governance review remains a release gate.

## Design decisions

- The platform is a research utility, not a medical device or clinical decision-support system.
- Source uploads are processed in memory or temporary storage and are not persisted by the application.
- Only safe technical fields such as image dimensions, format, and a constrained DICOM modality code are returned.
- There is no account system, study database, model training, segmentation, or diagnostic classifier in the initial scope.
- The Compose port binds to loopback. Public exposure requires authentication, authorization, TLS, audit controls, privacy review, and institutional approval.
- The test client uses \`httpx2\`, the supported transport for current Starlette releases, instead of the deprecated \`httpx\` fallback.

## Release constraints

The repository can be run locally or through the localhost-only container profile. It is not ready for public or clinical deployment: it has no authentication, authorization, tenant isolation, audit logging, or clinical validation. No production target or credentials were supplied.
