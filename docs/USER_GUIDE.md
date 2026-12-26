# User guide

## Sign in and roles

A workspace administrator must first be provisioned locally using the command in [Authentication and roles](AUTHENTICATION.md). Sign in with the username and password supplied to you.

The available roles are:
- **Administrator:** manage accounts and access events, as well as all research functions.
- **Researcher:** create and archive studies, analyze images, and read results.
- **Viewer:** read studies and saved results without changing research data.

Administrators create accounts in the User management panel. New account credentials should be shared through an approved secure channel. Change the initial password after signing in.

## Open the workspace

Start the service locally or with Docker Compose, then open `http://127.0.0.1:8000`. The dashboard checks `/readyz` before loading workspace data.

## Create a research study

1. Enter a study name.
2. Optionally enter a short research description.
3. Select **Create study**.
4. Select the study in the left-hand list to filter its analyses.

Use internal research codes only. Do not put a patient's name, medical record number, date of birth, or other direct identifier in a study name or description.

## Analyze an image

1. Select a supported PNG, JPEG, TIFF, DICOM, or NIfTI file.
2. Optionally choose an active study.
3. Select **Run analysis**.
4. Review the numerical features shown after completion.

The source image is transmitted to the local API for bounded processing. The application does not save source pixels or the uploaded filename. Derived results are saved in SQLite so they can be revisited.

## Archive or reopen a study

Use the **Archive** control on an active study to prevent new analyses from being attached to it. Existing analysis records remain available. Use **Reopen** to make the study active again.

## Browse and export

The saved-analysis table supports pagination and filtering through study selection. Select **View** to show an existing result. Select **Export CSV** to export the current view, up to 10,000 records per request.

CSV export contains technical metadata and numerical features, not source image content or uploaded filenames.

## Interpret results carefully

Features are descriptive array statistics, not clinical findings. DICOM modality LUTs/VOI transforms and NIfTI physical voxel spacing/orientation are not applied in the current pipeline. Do not compare feature values across scanners or protocols without a documented preprocessing and normalization method. MIRAGE does not perform diagnosis, screening, triage, monitoring, or treatment recommendations.
