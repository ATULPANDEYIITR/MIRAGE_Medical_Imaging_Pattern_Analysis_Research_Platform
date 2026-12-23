# MIRAGE implementation plan

## Definition of done

- [x] Establish a research-only scope and explicitly exclude diagnosis or treatment recommendations.
- [x] Provide a versioned HTTP API with health and capability endpoints.
- [x] Accept bounded PNG, JPEG, and TIFF uploads; support DICOM and NIfTI through dedicated libraries.
- [x] Validate formats, dimensions, empty data, and upload/voxel limits before analysis.
- [x] Compute deterministic intensity, entropy, gradient, and 2D sharpness summaries.
- [x] Avoid persisting uploaded source images and avoid returning filenames or patient-identifying metadata.
- [x] Add unit and API tests for core flows and failure cases; measured local coverage is 95%.
- [x] Add CI, dependency update configuration, container build, and local-only Compose exposure.
- [x] Document setup, API use, configuration, limitations, and safe deployment.
- [ ] Run CI on GitHub-hosted Python 3.11, 3.12, and 3.13 workers and resolve any failures.
- [ ] Validate real DICOM and NIfTI fixtures in an environment where the optional imaging dependencies are installed.
- [ ] Complete an independent security, privacy, clinical governance, and performance review before any real patient data or public deployment.

## Milestones

1. **Core pipeline:** bounded decoding, feature extraction, API responses, and error handling.
2. **Quality controls:** tests, linting, type-safe boundaries, and security defaults.
3. **Delivery:** CI, dependency automation, container, and localhost-only Compose configuration.
4. **Operational readiness:** GitHub CI execution and independent review remain release gates.

## Design decisions

- The platform is a research utility, not a medical device or clinical decision-support system.
- Source uploads are processed in memory or temporary storage and are not persisted by the application.
- Only safe technical fields such as image dimensions, format, and a constrained DICOM modality code are returned.
- There is no account system, study database, model training, segmentation, or diagnostic classifier in the initial scope.
- The Compose port binds to loopback. Public exposure requires authentication, authorization, TLS, audit controls, privacy review, and institutional approval.
