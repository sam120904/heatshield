# Deployment guide

## Services

Docker Compose runs a FastAPI web service and one `alert-worker` service. The web container applies Alembic migrations before Uvicorn starts. The worker starts only after `/health/ready` succeeds. Keep the worker at one replica; web replicas may scale independently, though current in-memory rate limits are per process.

```powershell
Copy-Item .env.example .env
# Set production DATABASE_URL, CORS_ORIGINS, PUBLIC_BASE_URL, and notification credentials in .env
docker compose up --build -d
docker compose ps
```

Set `CORS_ORIGINS` to exact browser origins. Set `PUBLIC_BASE_URL` to the HTTPS service URL. Set `ADMIN_API_TOKEN` to a long random secret if operators need `POST /api/refresh`; otherwise leave it blank to disable the route. Set SMTP fields or `TELEGRAM_BOT_TOKEN` to enable contact verification and real notifications. Do not commit `.env`.

For PostgreSQL, provision a dedicated database/user with only the schema and CRUD privileges required by the app, set `DATABASE_URL`, and use the host's secret manager. The included Compose named volume is local single-host persistence, not a managed backup solution.

## Migrations and rollback

Compose runs `alembic upgrade head` before starting the web server. For non-Compose deployments, run that command once as a release step before bringing up web/worker processes. The token-hashing migration is intentionally forward-only: it preserves issued links by hashing their prior plaintext value, but the raw value cannot be reconstructed for the previous application version. Roll back application code only to a release that understands hashed tokens. Prefer a forward corrective migration over schema downgrade.

Back up before applying migrations. Validate the revision with `alembic current` and inspect `alembic history`. Restore a backup into a separate non-production database and verify health, subscriptions, and unsubscribe links before a production restore. No production backup or restore has been executed as part of this repository change.

## Health and shutdown

- `/health/live` reports that the web process can answer requests.
- `/health/ready` returns 200 only when a database query succeeds.
- `/api/health` provides compatibility status and upstream state.
- Compose restarts web and worker on failure. Stop with `docker compose down`; the named volume remains. `docker compose down -v` removes the database volume and should only be used when deliberately deleting local data.

Before deployment, choose and test a backup schedule and retention that match the service's recovery objectives. Use managed PostgreSQL backups or encrypted volume snapshots, restrict who can restore them, and periodically run a restoration drill.
