# Deployment guide

## Deployment scope

The supported default is a single-workspace local research deployment. The API does not include user authentication, authorization, tenant isolation, TLS termination, or institution-grade audit trails. Do not expose it directly to the public internet and do not use identifiable patient data without separate institutional approval and controls.

## Local development

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m uvicorn mirage.api:app --app-dir src --host 127.0.0.1 --port 8000
```

On macOS or Linux, activate with `source .venv/bin/activate`. The default local database is `data/mirage.sqlite3`; the `data/` directory is ignored by Git.

Create the first administrator with `python scripts/manage_users.py create-admin --username mirage-admin`. The command prompts for the password twice and refuses to create another first administrator once an active administrator exists. Then open `http://127.0.0.1:8000` and sign in. Readiness is checked at `/readyz`; API documentation is at `/docs`.

## Docker Compose

```bash
cp .env.example .env
docker compose config
docker compose up --build -d
docker compose ps
```

The service binds to loopback only, runs as UID 10001, uses a read-only root filesystem, drops Linux capabilities, enables `no-new-privileges`, and mounts a named volume at `/var/lib/mirage` for SQLite persistence. The readiness-based container health check includes a database query. After the container starts for the first time, create the first administrator interactively with `docker compose exec -it mirage python scripts/manage_users.py create-admin --username mirage-admin`.

Stop the service without deleting its named volume:

```bash
docker compose down
```

**Destructive warning:** `docker compose down -v` removes the database volume. Do not use it unless you intentionally want to delete the persisted workspace.

## Docker database backup

```bash
mkdir -p backups
docker compose exec -T mirage python scripts/manage_database.py backup \
  --source /var/lib/mirage/mirage.sqlite3 \
  --destination /tmp/mirage-backup.sqlite3
docker compose cp mirage:/tmp/mirage-backup.sqlite3 ./backups/mirage-backup.sqlite3
```

The backup command uses the SQLite backup API and performs an integrity check. Secure the resulting file; it contains research metadata and derived features.

## Docker database restore

Stop the application before replacing the live database. The service container must remain created while the backup is copied into its mounted volume.

```bash
docker compose stop mirage
docker compose cp ./backups/mirage-backup.sqlite3 mirage:/var/lib/mirage/restore.sqlite3
docker compose run --rm --no-deps --user 0 --entrypoint python mirage \
  scripts/manage_database.py restore \
  --source /var/lib/mirage/restore.sqlite3 \
  --destination /var/lib/mirage/mirage.sqlite3 \
  --overwrite
docker compose run --rm --no-deps --user 0 --entrypoint sh mirage \
  -c 'chown 10001:10001 /var/lib/mirage/mirage.sqlite3 && rm -f /var/lib/mirage/restore.sqlite3'
docker compose up -d
```

Verify `/readyz`, open the dashboard, and check the expected study/analysis counts after restoring.

## Environment variables

| Variable | Default | Purpose |
|---|---:|---|
| `MIRAGE_MAX_UPLOAD_BYTES` | 26214400 | Maximum image upload bytes |
| `MIRAGE_MAX_VOXELS` | 10000000 | Maximum decoded pixel/voxel count |
| `MIRAGE_MAX_CONCURRENT_ANALYSES` | 2 | Process-local analysis concurrency |
| `MIRAGE_DATABASE_PATH` | data/mirage.sqlite3 | SQLite database file path |

The Compose file overrides the database path to the persistent named volume. Review upload, voxel, and concurrency values against the memory and CPU available to the host.

## External or institutional hosting

A production-facing deployment requires an independently selected identity provider or authenticated gateway, authorization policy, TLS, network segmentation, centralized and access-controlled audit logging, data-retention rules, encrypted backups, monitoring, incident response, privacy review, and clinical/research governance. Configure these outside MIRAGE and test them before enabling network access. No such gateway or production cloud target is included in this repository.
