# HeatShield architecture

## Runtime components

- `backend.main:app` is the FastAPI entry point. It serves the static frontend and public forecast, scenario, subscription, unsubscribe, health, and alert-history routes.
- `backend.weather` retrieves Open-Meteo forecasts and geocoding results, calculates risk values, and caches forecasts in memory and in SQLAlchemy storage.
- `backend.database` configures SQLAlchemy for SQLite by default or PostgreSQL when `DATABASE_URL` is set. Alembic owns schema migrations.
- `backend.models` defines subscribers, forecast snapshots, alerts, and notification logs.
- `backend.scheduler.run_alert_check` evaluates active verified subscriptions and inserts uniquely keyed notification jobs. `process_notification_jobs` claims and delivers queued work with expiring leases and bounded retries.
- `backend.worker` runs forecast evaluation every 30 minutes, delivery polling every 30 seconds, and a database heartbeat in a separate APScheduler process.
- `backend.notifications` selects console dry-run, SMTP, or Telegram delivery using environment-backed settings.
- The frontend is static HTML, CSS, and JavaScript under `frontend/`; its API calls do not carry an account session or API key.
- Docker runs Alembic migrations before Uvicorn. Compose uses a persistent named volume for SQLite. The GitHub Actions workflow runs pytest and Ruff.

## Request and notification flow

1. Browser requests forecast and dashboard routes. These routes are intentionally public and use request validation, CORS origin restrictions, and IP-keyed rate limiting.
2. A subscription POST validates contact format, location, language, and threshold, creates a subscriber and unsubscribe capability, stores a SHA-256 digest, and returns the raw cancellation token to the caller once.
3. The worker evaluates active verified subscribers every 30 minutes, deduplicates forecast alerts, and persists one notification job per subscriber/alert pair.
4. The worker claims due jobs in a short database transaction. It checks current subscription status, sends through the provider adapter, and records job and notification-log status. Expired processing leases become retryable after a worker crash.
5. The cancellation endpoint hashes the presented capability and disables the corresponding subscriber. Alert delivery creates an additional hashed capability so its unsubscribe link remains usable without retaining the original token.

## Persistence

The schema is introduced by `migrations/versions/627eb5bd3323_initial_persistence.py`, token hashing by `migrations/versions/c4a81b2f7d10_hash_unsubscribe_tokens.py`, consent/verification state by `d79a3f5b21c4`, durable notification jobs by `e2309a1c7b55`, and worker liveness by `f610b73c29a8`. Subscriber rows contain contact data and the SHA-256 digest of the initial unsubscribe token. Additional alert-link token digests are in `subscriber_tokens`. `init_db()` still calls `create_all()` at application startup for local convenience; deployment migrations remain required to evolve existing schemas.

## Current operational boundaries

- The app has no end-user accounts. Forecast, history, and subscription endpoints are public; unsubscribe requires a secret capability. Cache refresh requires an operator header secret and is disabled when that secret is unset.
- The scheduler runs in a separate worker process. Database uniqueness and atomic job claims reduce duplicate evaluation/delivery across multiple workers, though duplicate delivery remains possible after ambiguous provider outcomes.
- SMTP and Telegram are outbound-only integrations. The Telegram bot token is supplied through server configuration; Telegram subscribers provide a numeric chat ID.
- Readiness requires a database connection and current Alembic revision. Health reports worker heartbeat state, while admin queue status reports delivery backlog; neither can prove a third-party provider will accept future sends.
- This is a prototype for controlled review, not a validated public warning service.
