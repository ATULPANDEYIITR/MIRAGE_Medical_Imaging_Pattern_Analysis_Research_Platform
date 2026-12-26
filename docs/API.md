# API reference

The interactive OpenAPI reference is served at `/docs` while the local service is running.

All research and account-management routes except setup status and login require an active session. Mutating routes require the CSRF cookie in the `X-MIRAGE-CSRF` request header. Administrator-only routes additionally enforce the `admin` role; research mutations require `admin` or `researcher`; `viewer` is read-only. All routes are same-origin. JSON validation errors use FastAPI's standard 422 response. Application errors return a `detail` object containing a stable `code` and safe `message`. Responses include `X-Request-ID`.

| Method | Route | Purpose |
|---|---|---|
| GET | `/healthz` | Process liveness |
| GET | `/readyz` | Database readiness |
| GET | `/api/v1/capabilities` | Formats, limits, retention and research-scope declaration |
| GET | `/api/v1/dashboard/summary` | Active/archived study and analysis counts |
| GET | `/api/v1/studies` | Search/list studies; optional `status`, `q`, `limit`, `offset` |
| POST | `/api/v1/studies` | Create a study with `name` and optional `description` |
| GET | `/api/v1/studies/{study_id}` | Read study metadata |
| PATCH | `/api/v1/studies/{study_id}` | Set `status` to `active` or `archived` |
| POST | `/api/v1/analyze` | Multipart file analysis; optional `study_id` form field |
| GET | `/api/v1/analyses` | Paginated analysis history; optional `study_id` filter |
| GET | `/api/v1/analyses/{analysis_id}` | Read one saved derived result |
| GET | `/api/v1/analyses/export.csv` | Export up to 10,000 derived-result rows as CSV |

## Example requests

Create a study:

```bash
curl --fail-with-body -X POST http://127.0.0.1:8000/api/v1/studies \
  -H "Content-Type: application/json" \
  -d '{"name":"Synthetic MRI texture study","description":"Protocol A"}'
```

Analyze an image and attach the result:

```bash
curl --fail-with-body -X POST http://127.0.0.1:8000/api/v1/analyze \
  -F "file=@sample.png" \
  -F "study_id=REPLACE_WITH_STUDY_UUID"
```

List the most recent records for a study:

```bash
curl "http://127.0.0.1:8000/api/v1/analyses?study_id=REPLACE_WITH_STUDY_UUID&limit=20&offset=0"
```

Export a study:

```bash
curl -o mirage-analyses.csv \
  "http://127.0.0.1:8000/api/v1/analyses/export.csv?study_id=REPLACE_WITH_STUDY_UUID"
```

The API does not implement authentication or authorization. Keep it on loopback or behind an institution-approved access-control boundary.
