# Operations

## Routine checks

- Confirm the web service passes `/health/ready` and `/health/live`.
- Check `docker compose ps` for web and the `alert-worker`; `/api/health` reports worker heartbeat as running, stale, or missing. The admin queue status includes the heartbeat age in seconds. Keep one worker replica for predictable polling; job claims are database-backed if an additional worker is temporarily needed.
- Inspect worker logs for `Alert worker started`, `subscriber_check_failed`, and provider exception class names. Subscriber contact values and tokens should not be logged.
- Inspect `GET /api/notifications/status` using `X-Admin-Token` for queued/processing/sent/failed/cancelled counts and oldest queued age. Inspect `notification_log` for each attempt. Transient failures retry up to five attempts; terminal failed jobs can be reset with the operator-only `POST /api/notifications/retry-failed`.
- Confirm `/api/health` shows a usable upstream state before relying on forecast checks.

## Backup and restore

For PostgreSQL, use managed backups or `pg_dump`/`pg_restore` with a restricted account. Encrypt backup artifacts, keep credentials in a secret manager, set a retention window, and restore to a separate database regularly. For local SQLite only, stop both web and worker before copying the file; an online file copy may be inconsistent. Keep migration revisions with the deployment and run `alembic upgrade head` after restore if required.

This repository does not provision backups and no restoration test against production infrastructure has run. Establish recovery-point and recovery-time objectives with the operator before serving real users.

## Failure handling and safe operations

- Provider setup failures prevent a new subscription from remaining in the database.
- Expired verification codes return an expiry response; users can submit a fresh subscription. There is no resend control.
- Transient network errors, SMTP disconnects, HTTP 408/425/429, and 5xx responses retry with bounded exponential backoff and jitter. HTTP 429/eligible responses honor `Retry-After`. Permanent provider failures stop after one attempt. A provider timeout can mean the provider accepted a message even if the app did not receive confirmation; retrying may duplicate it.
- Queue claims are database-backed and unique per subscriber/alert. Multiple workers can claim distinct work, but the deployment currently declares one worker for predictable forecast polling.
- Cache refresh requires `X-Admin-Token`; keep it out of browser code and logs. If unset, refresh is unavailable.
- Do not place live SMTP, Telegram, database, or admin credentials in issue reports, test fixtures, screenshots, or repository files.
