# API reference

The interactive OpenAPI reference is served at `/docs` while the local service is running.

Public routes include `/healthz`, `/readyz`, `/api/v1/auth/setup-status`, and `POST /api/v1/auth/login`. All research and account-management routes except those public routes require an active session. Mutating routes require the CSRF cookie in the `X-MIRAGE-CSRF` request header. Administrator-only routes additionally enforce the `admin` role; research mutations require `admin` or `researcher`; `viewer` is read-only. All routes are same-origin. JSON validation errors use FastAPI's standard 422 response. Application errors return a `detail` object containing a stable `code` and safe `message`. Database unavailability returns `503 database_unavailable`; a future schema version returns `503 database_schema_unsupported` without modifying the database. Responses include `X-Request-ID`.

| Method | Route | Purpose |
|---|---|---|
| GET | `/healthz` | Process liveness |
| GET | `/readyz` | Database readiness |
| GET | `/api/v1/auth/setup-status` | Whether initial administrator setup has been completed (public) |
| POST | `/api/v1/auth/login` | Sign in and establish session/CSRF cookies (public) |
| GET | `/api/v1/auth/me` | Read the current session/account |
| POST | `/api/v1/auth/logout` | Revoke the current session |
| POST | `/api/v1/auth/change-password` | Change password and revoke sessions |
| GET | `/api/v1/users` | List accounts (administrator only) |
| POST | `/api/v1/users` | Create an account (administrator only) |
| PATCH | `/api/v1/users/{user_id}` | Update role/active state (administrator only) |
| GET | `/api/v1/audit-events` | Read account and research activity audit events (administrator only; bounded pagination) |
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

Sign in and save the session cookie:

```bash
curl --fail-with-body -c mirage-cookies.txt -X POST \
  -H "Content-Type: application/json" \
  -d '{"username":"mirage-admin","password":"YOUR_PASSWORD"}' \
  http://127.0.0.1:8000/api/v1/auth/login \
  -o mirage-login.json

CSRF_TOKEN=$(python -c 'import json; print(json.load(open("mirage-login.json"))["csrf_token"])')
```

Create a study:

```bash
curl --fail-with-body -b mirage-cookies.txt -X POST http://127.0.0.1:8000/api/v1/studies \
  -H "X-MIRAGE-CSRF: $CSRF_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Synthetic MRI texture study","description":"Protocol A"}'
```

Analyze an image and attach the result:

```bash
curl --fail-with-body -b mirage-cookies.txt -X POST http://127.0.0.1:8000/api/v1/analyze \
  -H "X-MIRAGE-CSRF: $CSRF_TOKEN" \
  -F "file=@sample.png" \
  -F "study_id=REPLACE_WITH_STUDY_UUID"
```

List the most recent records for a study:

```bash
curl --cookie mirage-cookies.txt \
  "http://127.0.0.1:8000/api/v1/analyses?study_id=REPLACE_WITH_STUDY_UUID&limit=20&offset=0"
```

Export a study:

```bash
curl --cookie mirage-cookies.txt -o mirage-analyses.csv \
  "http://127.0.0.1:8000/api/v1/analyses/export.csv?study_id=REPLACE_WITH_STUDY_UUID"
```

Read the current account:

```bash
curl --cookie mirage-cookies.txt http://127.0.0.1:8000/api/v1/auth/me
```


Mutating authenticated requests must include the CSRF cookie value in the `X-MIRAGE-CSRF` header. Use `MIRAGE_COOKIE_SECURE=true` when serving through HTTPS; the application does not terminate TLS.
