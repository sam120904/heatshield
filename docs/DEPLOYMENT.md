# Deployment guide

## Recommended production layout

Use Vercel for the FastAPI web app and its static frontend, a managed PostgreSQL database for persistent data, and one always-on container worker for scheduled alerts and queued email delivery.

```text
Browser ── HTTPS ──> Vercel FastAPI app ──┐
                                          ├── Managed PostgreSQL
Worker container ─────────────────────────┘
       └── SMTP provider
```

The repository's Vercel entry point is `backend.main:app` in `pyproject.toml`. Its `[project].dependencies` list supplies the Python packages Vercel installs, and `.python-version` pins Python 3.12. The FastAPI app contains the API routes and serves the frontend, translations, service worker, and vendor assets. Vercel's FastAPI integration supports this custom entry point and static files mounted by FastAPI. `requirements.txt` is used for local development; `requirements-api.txt` is used by the Docker image. `vercel.json` gives the FastAPI Function a 60-second maximum duration for upstream weather and SMTP requests.

The current `backend.worker` is a long-running APScheduler process. It checks forecasts every 30 minutes, processes the notification queue every 30 seconds, and records a worker heartbeat. A Vercel Function is request-driven and does not keep this process alive. Keep exactly one copy of the existing worker running on a background-worker/container host such as Render or Railway. The Vercel Cron alternative requires a protected HTTP cron endpoint, which this repository does not currently provide; Vercel Hobby cron schedules also run at most once per day and cannot preserve the current cadence.

Do not use SQLite for a Vercel deployment. Function instances can be replaced and do not share a durable local filesystem. Use the same managed PostgreSQL database for the Vercel app and the worker. For Vercel's current Python/FastAPI behavior, see [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi), [Python Functions](https://vercel.com/docs/functions/runtimes/python), [environment variables](https://vercel.com/docs/environment-variables), and [Cron Job usage limits](https://vercel.com/docs/schedules/cron-jobs/usage-and-pricing).

## 1. Provision PostgreSQL

Create a production PostgreSQL database with a provider such as Neon or another managed Postgres service. Copy its TLS-enabled connection URL; use the provider's pooled connection URL when available. The URL must be a PostgreSQL URL such as `postgresql://...`; the application adapts it to the psycopg 3 SQLAlchemy driver.

Use a separate database or branch for Vercel Preview deployments. Do not point Preview deployments at production data. Configure the same production `DATABASE_URL` for the Vercel Production environment and the background worker. Use the database provider's backup and restore features.

## 2. Import the repository into Vercel

1. Push the repository to GitHub and import it from the Vercel dashboard.
2. Set the project root directory to the repository root (`./`).
3. Keep the detected FastAPI/Python framework configuration and automatic build settings. Vercel reads Python dependencies from the root `requirements.txt` and the custom application entry point from `pyproject.toml`.
4. Leave the output directory empty. Do not use the Dockerfile as the Vercel web build; it is used for the separate worker service.
5. Deploy a Preview first. Configure Preview variables with a non-production database and non-production email credentials before testing it.

The Git integration creates Preview deployments for branch changes and Production deployments for the configured production branch.

## 3. Configure Vercel environment variables

Add these in **Project Settings → Environment Variables**. Choose Production and Preview targets deliberately. Secret values must be added as server-side variables, without a `NEXT_PUBLIC_` prefix. After changing variables, make a new deployment so the functions receive the new values.

| Variable | Required | Guidance |
| --- | --- | --- |
| `DATABASE_URL` | Yes | TLS-enabled managed PostgreSQL URL. Never use the SQLite default on Vercel. |
| `PUBLIC_BASE_URL` | Yes | Canonical HTTPS origin, for example `https://your-domain.example`; no trailing slash. Used in verification and unsubscribe links. |
| `CORS_ORIGINS` | Recommended | Comma-separated exact browser origins, including the production Vercel domain and any custom domain. The frontend and API are same-origin in this setup. |
| `SMTP_HOST` | For email | SMTP provider host. Gmail uses `smtp.gmail.com`. |
| `SMTP_PORT` | For email | `587` for STARTTLS, which the current SMTP adapter uses. |
| `SMTP_FROM` | For email | A sender address authorized by the SMTP provider. |
| `SMTP_USERNAME` | For email | SMTP account username; for Gmail, the full Gmail address. |
| `SMTP_PASSWORD` | For email | SMTP credential. For Gmail, use an app password, not the regular account password. Mark it Secret. |
| `TELEGRAM_BOT_TOKEN` | Optional | Set only if Telegram delivery is also used. |
| `ADMIN_API_TOKEN` | Optional | Long random secret for operator-only routes such as `/api/refresh`; leave empty to keep that route disabled. |
| `RATE_LIMIT` | Optional | Defaults to `60/minute`. Current rate limiting is in-memory per function instance, so it is not a global production abuse limit. |
| `HEATWAVE_THRESHOLDS_JSON` | Optional | JSON override for the configured regional thresholds. |

For Gmail, generate a dedicated app password after enabling 2-Step Verification. Store it only in Vercel's Production environment and in the worker host's secret settings. Do not put it in `vercel.json`, the committed `.env.example`, GitHub, or chat. Rotate any credential that has been exposed.

Set `PUBLIC_BASE_URL` to the final custom domain after attaching it. If API calls are made from another origin, include that exact HTTPS origin in `CORS_ORIGINS`; do not use `*` for a credentialed production app.

## 4. Apply database migrations

Run Alembic against the production database before sending production traffic, then run it for each later schema release before deploying code that depends on the new schema. Do not run migrations concurrently from every serverless instance. The app's startup `create_all` convenience is not a substitute for Alembic: `/health/ready` checks that the database is at the current migration head.

From PowerShell at the repository root, install the repository dependencies and enter the production database URL without putting it in a command or shell history:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$secureDatabaseUrl = Read-Host "Paste the production PostgreSQL URL" -AsSecureString
$env:DATABASE_URL = [System.Net.NetworkCredential]::new("", $secureDatabaseUrl).Password
.\.venv\Scripts\python.exe -m alembic upgrade head
Remove-Item Env:DATABASE_URL
```

Run this from a trusted machine with network access to the database. Keep the PostgreSQL URL private; never paste it into a Git-tracked file. For future releases, use a protected migration job with a GitHub Actions secret or an equivalent secret manager.

## 5. Run the alert worker

Create one background-worker service from the same GitHub repository on a host that supports a persistent Docker container.

- Use the repository `Dockerfile`.
- Start command: `python -m backend.worker`.
- Set `DATABASE_URL` to the same production PostgreSQL database as Vercel.
- Set the same SMTP or Telegram credentials and `PUBLIC_BASE_URL` as Production Vercel.
- Set `CORS_ORIGINS` and other application settings as needed. The worker does not serve browser requests, but it uses the same settings module.
- Keep one worker replica. The worker coordinates queue delivery with database leases, but forecast evaluation is designed to run in a single worker.
- Configure automatic restarts and watch the worker logs. Confirm its heartbeat reports `running` in `GET /api/health` after it starts.

Deploy the worker only after the production database migration succeeds. Do not start `python -m backend.worker` as part of the Vercel Function or web app startup.

## 6. Verify Preview before Production

Check the deployed Preview URL:

1. `GET /` loads the dashboard; `/style.css`, `/script.js`, `/manifest.json`, `/service-worker.js`, `/vendor/...`, and `/static/i18n/en.json` load successfully.
2. `GET /health/live` returns an alive response.
3. `GET /health/ready` returns HTTP 200. A 503 usually means the database is unavailable or the Alembic migration is missing/outdated.
4. `GET /api/health` reports `database: connected`; after starting the worker it should report `scheduler: running`.
5. Check a live weather route such as `GET /api/dashboard` and confirm the UI displays the upstream source and retrieval state.
6. Submit a test subscription to an email inbox you control. Confirm the verification email arrives, enter its code in the UI, and confirm that the subscription becomes active.
7. Check worker logs and the operator-only notification queue status after an alert is generated. Verify a real message and unsubscribe link end to end.

Only after Preview passes, set Production environment variables, apply migrations to the production database, start the production worker, and deploy the production branch. If using a custom domain, update `PUBLIC_BASE_URL` and `CORS_ORIGINS`, then redeploy.

## 7. SMTP troubleshooting

- `503 Contact verification delivery is not configured`: one or more of `SMTP_HOST`, `SMTP_FROM`, `SMTP_USERNAME`, or `SMTP_PASSWORD` is missing for that deployment environment.
- `502 Verification message could not be delivered`: check the Vercel function logs for the request and verify the SMTP host, port, sender authorization, account username, and app password. Also confirm the provider permits authenticated STARTTLS on port 587 from the runtime.
- A pending subscription stays inactive until its verification code is entered. Request a new subscription if the code expires; codes expire after 30 minutes.
- Scheduled notification failures appear in the worker logs and notification queue. A successful subscription verification does not prove later alert delivery; verify both paths.
- Keep separate Preview and Production email credentials. Never test by sending messages to addresses you do not control.

## Existing Docker deployment

For a single host with Docker Compose, copy `.env.example` to `.env`, set the database and provider credentials, then run:

```powershell
docker compose up --build -d
docker compose ps
```

Compose starts the FastAPI service and the worker and persists SQLite in a named volume by default. For multi-instance or production deployments, point both services at managed PostgreSQL. Stop the services with `docker compose down`; this keeps the named volume. `docker compose down -v` deletes that volume and its database.

## Operational notes

- Use a managed database backup schedule and periodically test restoring a backup.
- Keep Vercel Preview isolated from Production data and secrets.
- Rate limits are process-local in the current code; use an external shared limiter before treating the service as a public production warning system.
- This is a heat-risk prototype, not an official warning, medical assessment, or occupational safety system.
