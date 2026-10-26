# Testing

## Local checks

```powershell
python -m pytest -q
ruff check backend tests
alembic upgrade head
```

The pytest `conftest.py` overrides `DATABASE_URL` with a per-run SQLite file under the system temp directory and applies migrations before importing the app. Tests cannot use a developer's configured `.env` database. Outbound weather and notification calls are mocked where needed. Migration compatibility is also tested against a separate temporary SQLite database by creating the initial revision, inserting a plaintext legacy token, upgrading to head, and confirming the digest, deactivation of legacy subscriptions, and new queue/worker tables.

CI runs pytest and Ruff on Python 3.12 for pushes and pull requests. Real SMTP and Telegram tests are not part of normal CI and no real notifications were sent during this change.

## Coverage and known gaps

Tests cover API validation, token hashing on create, one-time verification, verification expiry, explicit consent, deletion, cache-refresh authorization, scheduler alert deduplication, durable queueing, transient delivery retry, concurrent worker claims, and expired lease recovery. More tests are still needed for SMTP/Telegram provider response classification, rate limits behind trusted proxies, and backup restoration. Those behaviors are not fully verified.
