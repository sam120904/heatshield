# Security audit (baseline)

Audit date: 2026-10-26. Scope: checked-in code, configuration, docs, tests, and CI. No production infrastructure or live notification credentials were inspected.

## Findings

### Resolved in current work — Unsubscribe capability stored as SHA-256 digest

Evidence at baseline: `Subscriber.unsubscribe_token` stored the bearer token. The new Alembic revision hashes existing values in place, preserving all already-issued links. New subscription and alert-link tokens are hashed before storage; only the raw token response or intended email link carries it. Unsubscribe disables the subscription, revoking every capability. Tokens remain non-expiring to preserve one-click links; retention/rotation is a remaining design choice.

### Mitigated, not resolved — Duplicate scheduler execution and provider ambiguity

Evidence at baseline: FastAPI lifespan started APScheduler in every web process. Scheduling now runs in `backend.worker`; alert dedupe keys and unique subscriber/alert jobs prevent duplicate logical queue entries. Workers atomically claim jobs, use five-minute leases, and retry transient failures up to five attempts. A provider can accept a message before a client timeout; subsequent retries can still duplicate delivery because external provider and database state cannot commit atomically.

### Mitigated — Cache refresh is operator-only

Evidence at baseline: `POST /api/refresh` was public. It now requires a constant-time checked `X-Admin-Token` matching `ADMIN_API_TOKEN`; when unset, the route returns 404. The secret must be provisioned out of band.

### Mitigated — Consent and contact verification

Evidence at baseline: syntax-only validation made new rows active. New subscription requires a consent field, records timestamp and policy version, and stays inactive until a one-time 30-minute code delivered by SMTP/Telegram is verified. No credentials means no new activation. Existing rows are deactivated during migration because consent/verification cannot be inferred. Code resend is not implemented.

### Medium — Contact and subscriber data are stored in clear text

Evidence: email/Telegram identifiers, optional name, location, and coordinates are persisted in subscriber rows without field encryption. A token-backed deletion endpoint removes subscriber/token/notification-log rows; inactive rows have no automatic retention purge. Remediation: use restricted database credentials and encrypted storage/backups, and define/implement a retention schedule.

### Mitigated with residual provider risk — Delivery failures and retries

Evidence at baseline: errors were converted to terminal `failed:<ExceptionClass>` log strings. Delivery now uses a durable queue with bounded retries, exponential backoff/jitter, `Retry-After` support, sanitized error classes, admin-only queue status, and an admin requeue endpoint. Provider-specific retry classification and integration behavior still need deployment validation.

### Mitigated — Health and logs provide limited operational detail

Evidence at baseline: health route returned basic database/scheduler/upstream state and HTTP logs included client address. Liveness/readiness now check the web and schema state, worker heartbeat is visible, queue counts/age are admin-only, and HTTP logs omit client IP. Provider success can still be ambiguous.

### Low — Schema creation runs on application startup

Evidence: lifespan calls `init_db()` and therefore SQLAlchemy `create_all()`, despite deployment also running Alembic. Remediation: make migrations the production schema path; keep test setup explicit.

## Existing controls verified

- `.env` is ignored and `.env.example` contains empty placeholders.
- Pydantic models validate subscription fields and coordinate pairs.
- CORS uses a configured origin list; default origins are localhost.
- SlowAPI limits many API routes by remote address, though proxy trust and shared multi-replica state are not configured.
- README includes Docker and deployment instructions; CI runs pytest and Ruff.

## Baseline checks

- `python -m pytest -q`: 36 passed.
- `ruff check backend tests`: passed.
- No live provider or production infrastructure checks were performed.

## Final verification for this change

- `python -m pytest -q`: 47 passed, including legacy token migration, verification, queue retry, concurrent job claims, lease recovery, and liveness/readiness probes.
- `ruff check backend tests`: passed.
- Temporary SQLite migration test upgraded an initial schema and verified that the previous token remains represented by its SHA-256 digest; legacy subscriptions are deactivated until re-consent and verification.
- Local database reports Alembic head `f610b73c29a8`.
- `node --check frontend/script.js` and `docker compose config --quiet`: passed. A Docker build succeeded after the runtime dependency and Compose changes; later code edits were covered by pytest, but the exact final worktree was not rebuilt.
- No live SMTP/Telegram message, production backup, restore, or deployment was performed.
