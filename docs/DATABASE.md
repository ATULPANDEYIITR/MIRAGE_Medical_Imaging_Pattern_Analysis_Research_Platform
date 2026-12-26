# Database and data lifecycle

## Storage model

MIRAGE uses SQLite for a compact, single-workspace research deployment. The database is created on first access and schema version 2 is tracked through SQLite's `PRAGMA user_version`.

### Tables

| Table | Purpose | Stored fields |
|---|---|---|
| `studies` | Research workspace organization | UUID, name, optional description, active/archived status, created/updated timestamps |
| `analyses` | Derived analysis history | UUID, optional study UUID, format, constrained modality, serialized feature values, timestamp |
| `users` | Local accounts | UUID, normalized username, Argon2id password hash, role, active state, timestamps |
| `sessions` | Server-side sessions | UUID, user UUID, SHA-256 session-token hash, CSRF-token hash, expiry/revocation timestamps |
| `auth_events` | Account and authentication events | actor UUID where known, action, resource reference, request ID, safe details, timestamp |
| `login_attempts` | Login throttling | SHA-256 normalized-username key, failure count/window, lock expiry |

Indexes support study-based and chronological analysis listing. Foreign keys are enabled on every connection. A deleted study is not currently exposed through the API; the schema uses `ON DELETE SET NULL` as a defensive relational rule.

## What is and is not retained

- Original image bytes are read transiently and are not inserted into SQLite.
- The upload's submitted filename is not written to the database or returned in the result.
- Patient-identifying DICOM metadata is not returned or stored.
- Derived numerical features and technical fields are stored so researchers can revisit results and export CSV.
- Local usernames, password hashes, role assignments, session-token hashes, CSRF-token hashes, and account audit events are stored. Raw passwords and raw session/CSRF tokens are not stored.
- Study names and descriptions are user-entered metadata. Use research codes and do not enter patient names, medical record numbers, dates of birth, or other direct identifiers.
- Database and backup files may still be sensitive research records. On POSIX hosts, the database and backup files are set to owner-only mode (0600); a newly created database directory is requested as 0700. Existing directory permissions are not changed. On Windows, inherited NTFS ACLs apply and must be reviewed separately. Restrict filesystem access and protect off-host backups.

## Transactions and integrity

- Every operation uses a short-lived SQLite connection with foreign keys and a 5-second busy timeout.
- SQLite write-ahead logging (WAL) is enabled.
- Study creation and analysis insertion use parameterized SQL.
- API database failures return a consistent `503 database_unavailable` response. A database version newer than the application returns `503 database_schema_unsupported`; the application does not attempt an automatic downgrade.
- The database readiness endpoint runs a trivial query. It does not verify backup freshness or external storage health.

## Backup and restore

Use `scripts/manage_database.py` to make a transactionally consistent snapshot using SQLite's backup API. Do not copy a live SQLite database file with ordinary filesystem copy tools: WAL state may be required for a consistent snapshot.

Local backup:

```bash
python scripts/manage_database.py backup \
  --source data/mirage.sqlite3 \
  --destination backups/mirage-backup.sqlite3
```

Local restore requires the application to be stopped:

```bash
python scripts/manage_database.py restore \
  --source backups/mirage-backup.sqlite3 \
  --destination data/mirage.sqlite3 \
  --overwrite
```

The script checks the copied database with `PRAGMA integrity_check` before replacing the destination. Keep backup copies encrypted and access-controlled according to the applicable research-data policy. Test restoration periodically.

## Migration policy

Schema changes must increment `ResearchStore.SCHEMA_VERSION` and add an explicit forward migration before a release. Version 2 migrates an existing version-1 studies/analyses database by adding account, session, audit-event, and login-throttling tables without deleting existing records. The initializer refuses to open a database whose `user_version` is greater than the code supports. Never silently downgrade or recreate an incompatible database.
