# Implementation plan

This plan tracks changes against the baseline repository audit. Existing README/manual, Docker setup, `.env.example`, CORS configuration, CI, schema validation, rate limits, and baseline tests are already present and will be retained rather than recreated.

## Prioritized phases

1. **Token/privacy and public routes — implemented:** migrated old token values to SHA-256 digests without invalidating existing links; added per-alert hashed link tokens, a token-backed deletion endpoint, and operator-only refresh. Unsubscribe tokens are intentionally non-expiring until revocation.
2. **Scheduler and delivery reliability — implemented with limits:** separated the worker from web, persisted unique jobs, used conditional atomic claims, five-minute leases, transient retries/backoff/`Retry-After`, operator status/requeue controls, and heartbeat. External provider calls remain at-least-once; ambiguous timeouts can duplicate delivery. Fixed 12-hour alert dedupe buckets may cause boundary behavior.
3. **Consent and verification — implemented:** required affirmative consent, recorded timestamp/version, normalized email, and verified email/Telegram contacts with one-time 30-minute codes. Existing rows are retained but deactivated because historical consent cannot be inferred. Code resend is not implemented.
4. **Production operations — partially implemented:** added liveness/readiness, migration release step, worker/queue status, admin queue retry, and backup/restore instructions. CORS must be configured per deployment. Rate limits remain in-memory/per-IP and there is no live backup restoration or external metrics integration.
5. **Tests and CI — implemented with gaps:** expanded pytest coverage for hashing, consent, verification, deletion, queue retry, concurrent claiming, lease recovery, and legacy migration. Pytest now forces a per-run temp database and runs migrations before app import; CI runs migrations, pytest, and Ruff. Real provider, proxy, and restoration tests remain external/unimplemented.
6. **Documentation and review — implemented:** added Security & Privacy, Deployment, Operations, Testing, Architecture, Security Audit, and Implementation Plan documents; updated README and user manual. Final validation: 47 tests pass, Ruff passes, current Alembic head is `f610b73c29a8`, and JavaScript syntax/Compose config validate. A Docker build succeeded after the runtime dependency and Compose changes; later code edits were covered by pytest, but a final rebuild of the exact worktree was not completed.

## Completion evidence

Baseline: pytest 36 passed; Ruff passed. Implementation tasks will be marked complete only after code and corresponding checks exist. External infrastructure, live credentials, real sends, production backup restoration, and legal compliance review are out of scope for local changes and will remain explicit dependencies.
