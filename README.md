# HeatShield — Environmental Heat Intelligence Prototype

HeatShield is a full-stack college project prototype built with FastAPI, vanilla HTML/CSS/JavaScript, SQLite/SQLAlchemy, and Open-Meteo. It is designed to demonstrate working forecast retrieval, persistent subscriptions, scheduled notifications, neighborhood search, calculation methods, and source-aware offline behavior. It is not an operational public warning system.

## Features

- Live Open-Meteo forecasts for Delhi, Jaipur, Lucknow, Ahmedabad, and Nagpur; live mode is the default. Bundled CSV values are synthetic demo/fallback examples and are visibly identified.
- India place geocoding, browser location selection, coordinate-based weather/forecast/dashboard requests, and a Leaflet map with clickable backend-fed markers.
- Forecast chart for air temperature, estimated NWS Heat Index, and estimated WBGT, with source and retrieval timestamps.
- Backend project risk bands, configurable IMD-criteria input indicator, Hindi/English advisories, and an interactive scenario panel.
- Persistent SQLite forecast snapshots (10-minute TTL), subscriber records, alerts, and notification logs. `DATABASE_URL` supports PostgreSQL.
- APScheduler forecast alert checks every 30 minutes, twelve-hour city/band deduplication, email and Telegram adapters, and console dry-run by default.
- PWA manifest/service worker, local Leaflet and Chart.js files, saved dashboard for offline viewing, responsive layout, dark mode, and Hindi/English UI selection.
- FastAPI rate limits, configured CORS origins, structured HTTP logs, health diagnostics, Docker Compose, Alembic migrations, and GitHub Actions CI.

## Run locally on Windows

Open PowerShell in this project directory.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
alembic upgrade head
python -m uvicorn backend.main:app --reload
```

Open **http://127.0.0.1:8000**. The FastAPI process serves the frontend and API together. Interactive API docs are at **http://127.0.0.1:8000/docs** and health diagnostics at **http://127.0.0.1:8000/api/health**.

For the complete local setup, run the alert worker in a second terminal with `python -m backend.worker`; Docker Compose starts both services automatically.

If PowerShell blocks venv activation, use the venv interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Optionally, to edit/serve the vanilla frontend separately, run this in a second PowerShell window:

```powershell
python -m http.server 5500 --directory frontend
```

Then open **http://127.0.0.1:5500**. The example CORS list already allows both local origins. Browser geolocation and service workers require localhost/127.0.0.1 or HTTPS.

For the simplest run, use **http://127.0.0.1:8000**. The `:5500` address is served by a separate `http.server` process; if that process stops, an already-open browser tab can continue showing its old rendered page or saved offline dashboard. It is not evidence that the forecast is current. Restart the static server or return to `:8000`, then refresh. Check `/api/health` for the upstream status and confirm the dashboard source badge says `LIVE`.

The backend initializes missing tables at startup as a local convenience. Existing databases must be upgraded with `alembic upgrade head` before the new app version starts; the local database is `heatshield.db` and is ignored by Git.

## Configuration

Copy `.env.example` to `.env`. Empty delivery credentials select console dry-run for scheduled alerts, but new subscriptions require a configured email or Telegram provider for contact verification. Do not commit `.env` or put secrets in frontend files.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy database. Default `sqlite:///./heatshield.db`; PostgreSQL URLs are supported. |
| `CORS_ORIGINS` | Comma-separated allowed browser origins. |
| `RATE_LIMIT` | SlowAPI limit for public API routes, default `60/minute`. |
| `ADMIN_API_TOKEN` | Optional operator secret required by `POST /api/refresh`. Leave unset to disable cache refresh. |
| `PUBLIC_BASE_URL` | Public application URL embedded in unsubscribe confirmations. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USERNAME`, `SMTP_PASSWORD` | SMTP email delivery. All fields except port are required to enable it. |
| `TELEGRAM_BOT_TOKEN` | Enables Telegram delivery; subscriber contact value must be the numeric chat ID. |
| `HEATWAVE_THRESHOLDS_JSON` | Optional JSON override for the `plains`, `coastal`, and `hilly` indicator thresholds. Blank uses `backend/config.py`. |

Example threshold override:

```text
HEATWAVE_THRESHOLDS_JSON={"plains":{"minimum_max_temp_c":40,"departure_c":4.5},"coastal":{"minimum_max_temp_c":37,"departure_c":4.5},"hilly":{"minimum_max_temp_c":30,"departure_c":4.5}}
```

## Main API

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Database connectivity and last known upstream status. |
| `GET /health/live` | Process liveness probe. |
| `GET /health/ready` | Database-backed readiness probe (503 when unavailable). |
| `GET /api/locations` | Preset city coordinates. |
| `GET /api/geocode?q=Delhi` | India-biased Open-Meteo place search. `/api/location-search` remains as an alias. |
| `GET /api/weather?city=Delhi` | Forecast and calculations for a preset city; optional `latitude`, `longitude`, `name` select coordinates. |
| `GET /api/forecast?city=Delhi` | Same response contract, with forecast records; accepts coordinates. |
| `GET /api/dashboard?city=Delhi` | Consolidated forecast, risks, advisories; accepts coordinates and `language=en|hi`. |
| `GET /api/location-dashboard?...` | Original custom-place route retained. |
| `GET /api/risks?source=live` | Backend risk summary for the preset cities. |
| `GET /api/advisories?city=Delhi&language=hi` | Backend risk band and localized guidance. |
| `POST /api/scenario` | Backend Heat Index, project band, and WBGT estimate. Legacy `illustrative_proxy_*` response fields remain only for older clients. |
| `POST /api/subscribe` | Record explicit consent and start email/Telegram contact verification. Requires configured delivery credentials. |
| `POST /api/verify` | Verify the one-time contact code before enabling notifications. |
| `POST /api/unsubscribe` | Deactivate using JSON body `{"token":"..."}`. Email confirmation link opens `/static/unsubscribe.html`. |
| `POST /api/delete-subscription` | Delete a subscriber and associated notification logs using the unsubscribe token. |
| `GET /api/notifications/status` | Operator-only queue counts and oldest queued age; requires `X-Admin-Token`. |
| `POST /api/notifications/retry-failed` | Operator-only reset of terminal failed jobs; requires `X-Admin-Token`. |
| `GET /api/alerts/history?city=Delhi` | Persistent forecast alert history. |
| `POST /api/refresh` | Operator-only cache refresh; requires `X-Admin-Token` matching `ADMIN_API_TOKEN`. Disabled if no token is configured. |

For custom coordinates, supply both latitude and longitude inside the supported India map area. Custom-place forecasts are live-only: a provider error is returned rather than substituting a different city's sample data.

## Subscriptions and scheduled notifications

The scheduler checks active subscribers every 30 minutes. It only evaluates live forecast responses; synthetic fallback records are skipped. It compares the current project risk band with each subscriber's selected threshold and deduplicates a city/band alert for twelve hours. Each alert includes its peak forecast time, temperature, humidity, wind, estimated WBGT, three precautions, and an explicit statement that it is not an official warning.

With no delivery credentials, a console dry-run is printed for scheduled alert delivery; no email or Telegram alert is sent, and new subscriptions cannot be activated without contact verification. Unsubscribe capabilities and verification codes are SHA-256 hashed at rest. Run `alembic upgrade head` to migrate existing unsubscribe capabilities without invalidating their links. The separate `alert-worker` evaluates forecasts and processes a database-backed notification queue. Jobs use unique subscriber/alert keys, atomic claiming, five-minute leases, up to five attempts with exponential backoff and jitter, and provider `Retry-After` handling. A provider may accept a message before a timeout, so retrying an ambiguous failure can still duplicate a delivery. Use PostgreSQL for multi-instance deployments; SQLite is for local/single-host use.

## Heat methods, source labels, and limitations

- **NWS Heat Index:** combines air temperature and relative humidity and assumes shade and light wind. It does not incorporate solar radiation or wind.
- **Estimated WBGT:** uses the outdoor 70/20/10 wet-bulb/globe/dry-bulb combination. This prototype uses Stull's psychrometric wet-bulb approximation and a simplified 150 mm black-sphere solar absorption, convection, and radiation balance for globe temperature. It is not the full Liljegren method or an instrument reading. Psychrometric wet bulb is not natural wet bulb; cloud, long-wave radiation, ground reflection, local shade, surface conditions, and globe setup are simplified or missing. Do not use this estimate for occupational work/rest decisions or as a medical measurement.
- **Heatwave indicator:** configurable regional thresholds check forecast daily maximum temperature (default plains criterion 40°C) and can check departure from normal (4.5°C) only if that local input is provided. Open-Meteo forecast payloads used here do not include the local normal departure, so that criterion is unavailable in routine UI output. IMD declarations depend on station counts, geography, and persistence criteria. HeatShield only reports whether a configured input criterion is reached; it does not issue an IMD warning.
- Project risk bands are demonstration thresholds. Sample CSV observations are synthetic. Open-Meteo values are model forecasts, not ground observations. Source labels and retrieval times are shown in the UI.
- This is not an official warning, medical assessment, mortality prediction, or hospitalization forecast. A credible health-outcome model requires appropriate local health data, validation, and evaluation. Follow official local warnings and emergency guidance.
- The UI shell, Leaflet, and Chart.js are bundled locally. Live Open-Meteo requests, geocoding, and OpenStreetMap tiles still require an internet connection. The service worker can retain a previously fetched dashboard; cached values are explicitly marked stale/offline.

Method references: [Stull 2011 wet-bulb approximation](https://doi.org/10.1175/JAMC-D-11-0143.1), [NWS outdoor WBGT equation](https://www.weather.gov/ict/WBGT), [IMD heat-wave criteria](https://mausam.imd.gov.in/imd_latest/contents/pdf/pubbrochures/Heat%20Wave%20Warning%20Services.pdf), [Open-Meteo forecast API](https://open-meteo.com/en/docs), and [Open-Meteo geocoding API](https://open-meteo.com/en/docs/geocoding-api).

## Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Docker Compose persists the default SQLite database in a named volume. The container applies Alembic migrations before serving. Stop with `Ctrl+C`; stop and remove the container with `docker compose down` (the named volume remains).

## Deploy to Render or Railway

1. Push this repository to GitHub and create a Docker web service from the included `Dockerfile` plus a background worker using the same image and command `python -m backend.worker` (Render), or deploy using the included `docker-compose.yml` (Railway).
2. Provision PostgreSQL and set `DATABASE_URL` to its connection URL on both services. PostgreSQL URLs are adapted to the psycopg 3 SQLAlchemy driver. Keep exactly one `alert-worker` replica.
3. Set `PUBLIC_BASE_URL` to the HTTPS app URL; set `CORS_ORIGINS` to the exact frontend origin(s); set `RATE_LIMIT` appropriate to your demo.
4. Optionally set SMTP or Telegram credentials in the host's secret manager. Leave them unset to retain console dry-run delivery.
5. Start the worker after the web migration succeeds. The scheduler runs outside the web process; the web service can scale independently. Check `/health/ready`, `/api/health`, and the admin-only queue status. Do not use ephemeral container storage for the database; use managed Postgres (or an explicitly persistent disk for a single-instance demo).
6. Configure provider quotas/terms and monitor failed upstream state before showing the prototype.

A production review still needs operational monitoring, privacy/security review for contact data, backup restoration drills, and public-health validation beyond this college prototype.

For the Vercel setup, including PostgreSQL, SMTP, migrations, and the separate persistent alert worker, follow the [Vercel deployment guide](docs/DEPLOYMENT.md).

See [Architecture](docs/ARCHITECTURE.md), [Security Audit](docs/SECURITY_AUDIT.md), [Security & Privacy](docs/SECURITY_AND_PRIVACY.md), [Deployment](docs/DEPLOYMENT.md), [Operations](docs/OPERATIONS.md), [Testing](docs/TESTING.md), and the [Implementation Plan](docs/IMPLEMENTATION_PLAN.md) for current behavior and open production-readiness gaps.

## Tests and CI

Run the full test suite and lint checks from PowerShell:

```powershell
python -m pytest -q
ruff check backend tests
```

The tests cover calculations and risk thresholds, API validation, synthetic fallback behavior, geocoding and coordinates, persistent snapshots, consent and contact verification, token hashing and deletion, scheduler deduplication, durable queue retries and worker concurrency, Hindi advisories, translations, and PWA assets. The GitHub Actions workflow runs migrations, pytest, and Ruff. Open-Meteo and notification providers are mocked in normal tests; no real alert is sent by CI.
