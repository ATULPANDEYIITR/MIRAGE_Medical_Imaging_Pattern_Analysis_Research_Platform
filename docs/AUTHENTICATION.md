# Authentication and access control

## Supported access model

MIRAGE provides local account authentication for its single-workspace research deployment. Accounts are stored in the same SQLite database as research metadata. This is not a multi-tenant design and does not replace an institution's identity provider or access-governance process.

| Role | Read studies/results | Create studies and analyze images | Archive/reopen studies | Manage users and view auth audit |
|---|---:|---:|---:|---:|
| Administrator | Yes | Yes | Yes | Yes |
| Researcher | Yes | Yes | Yes | No |
| Viewer | Yes | No | No | No |

Authorization is enforced by FastAPI dependencies for every protected API route. Hiding controls in the browser is only a convenience and is not a security boundary.

## First administrator

A fresh database has no users. The first administrator must be created through a local command. There is intentionally no unauthenticated HTTP endpoint that creates an administrator.

Local development:

```bash
python scripts/manage_users.py create-admin --username mirage-admin
```

Docker Compose:

```bash
docker compose exec -it mirage python scripts/manage_users.py create-admin --username mirage-admin
```

The command prompts for the password and confirmation. Passwords must be 12-128 characters and cannot start or end with whitespace. The first-admin check and insert run in a single SQLite write transaction.

For controlled automation only, the command accepts `--password-stdin`:

```bash
printf '%s\\n' "$MIRAGE_BOOTSTRAP_ADMIN_PASSWORD" | \
  docker compose exec -T mirage python scripts/manage_users.py create-admin \
  --username mirage-admin --password-stdin
```

Do not put real passwords in command-line arguments, shell history, source control, CI logs, or shared terminal recordings. Prefer an interactive prompt for manual setup. Once an active administrator exists, this bootstrap command refuses to create another one.

## Account management

After signing in as an administrator, use the **User management** panel to create additional accounts, assign the administrator/researcher/viewer role, change roles, or disable/re-enable accounts. New users receive an initial password through the administrator; share it through an approved secure channel. The account holder should change it after sign-in through the password-change API.

The API prevents an administrator from disabling or demoting their own account and prevents changes that would leave the workspace without an active administrator. Disabling an account revokes its active sessions. A role change takes effect on the user's next API request because role membership is read from the database for each request.

## Passwords and sessions

- Passwords are stored as Argon2id hashes using `argon2-cffi`; plaintext passwords are never stored.
- Sessions use cryptographically random opaque tokens. The database stores SHA-256 token hashes, not the raw browser session token.
- The session cookie is `HttpOnly`, `SameSite=Lax`, path-scoped to `/`, and has an eight-hour maximum lifetime by default.
- A separate CSRF cookie is readable by same-origin browser JavaScript. State-changing requests must send the same token in the `X-MIRAGE-CSRF` header; the server checks the cookie/header match and stored token hash.
- Password changes revoke all sessions for that account. Logout revokes the current session.
- Failed login attempts are throttled per normalized username hash: five failures within a 15-minute window trigger a 15-minute lock by default. The server returns a generic credentials error and does not reveal whether a username exists.
- Session TTL and throttle values are configurable using the environment variables below.

| Variable | Default | Meaning |
|---|---:|---|
| `MIRAGE_SESSION_TTL_SECONDS` | 28800 | Absolute session lifetime |
| `MIRAGE_LOGIN_MAX_ATTEMPTS` | 5 | Failed attempts before temporary lock |
| `MIRAGE_LOGIN_WINDOW_SECONDS` | 900 | Login failure counting window |
| `MIRAGE_LOGIN_LOCK_SECONDS` | 900 | Lock duration after threshold |
| `MIRAGE_COOKIE_SECURE` | false | Add the Secure cookie attribute |

The default `MIRAGE_COOKIE_SECURE=false` is for the loopback HTTP development profile only. Set it to `true` whenever the browser reaches the app over HTTPS. The cookie setting does not itself configure TLS; TLS must be provided by the approved deployment boundary.

## Audit events

The `auth_events` table records successful sign-ins, failed sign-ins, sign-outs, password changes, first-admin bootstrap, user creation and user updates. It also records study creation/status changes, completed analyses, and CSV exports with the authenticated actor and request ID. Administrators can read the bounded, paginated event list through `GET /api/v1/audit-events` or the Recent research and account activity table in the dashboard.

Events record an actor where one is known, an action, resource reference, request ID, timestamp, and limited structured metadata. Research activity details contain only technical format, modality, study references, row counts, and status values. The administrator dashboard displays the most recent 50 events; the API supports bounded pagination. MIRAGE deliberately does not record passwords, session tokens, CSRF values, uploaded filenames, source image contents, or client IP addresses. This is an application event log, not an immutable or independently administered institutional audit service.

## Protected API behavior

- Research and account-management endpoints require a valid, active session.
- Research mutations require administrator or researcher role and valid CSRF proof.
- User-management and authentication-audit endpoints require the administrator role.
- Missing/expired sessions return `401`; insufficient role or invalid CSRF proof returns `403`; throttled login returns `429`.
- `/healthz`, `/readyz`, the static login page, `/api/v1/auth/setup-status`, and `POST /api/v1/auth/login` remain public for service monitoring and sign-in.

## Remaining identity controls

The local account system does not implement SSO/OIDC/SAML, MFA, email verification, password-reset email, external identity lifecycle sync, IP/device risk scoring, organization/tenant isolation, or tamper-resistant centralized audit storage. It is suitable as an access barrier for a controlled single-workspace local research tool, not as a substitute for enterprise identity architecture. Do not expose the application directly to the public internet.
