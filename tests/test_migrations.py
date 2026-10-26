import hashlib
import os
from pathlib import Path
import subprocess
import sys

from sqlalchemy import create_engine, text


def test_upgrade_preserves_legacy_unsubscribe_link_as_hash_and_adds_worker_schema(tmp_path):
    database = tmp_path / "migration.db"
    database_url = f"sqlite:///{database.as_posix()}"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = database_url
    project_root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "627eb5bd3323"],
                   cwd=project_root, env=environment, check=True,
                   capture_output=True, text=True, timeout=30)
    engine = create_engine(database_url)
    legacy_token = "legacy-unsubscribe-link-that-must-survive-upgrade"
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO subscribers (name, contact_type, contact_value, city, latitude, "
            "longitude, language, threshold_band, active, unsubscribe_token, created_at) "
            "VALUES ('Test', 'email', 'migration@example.com', 'Delhi', NULL, NULL, 'en', "
            "'High', 1, :token, CURRENT_TIMESTAMP)"), {"token": legacy_token})
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                   cwd=project_root, env=environment, check=True,
                   capture_output=True, text=True, timeout=30)
    with engine.connect() as connection:
        digest, active = connection.execute(text(
            "SELECT unsubscribe_token, active FROM subscribers WHERE contact_value = "
            "'migration@example.com'")).one()
        assert digest == hashlib.sha256(legacy_token.encode()).hexdigest()
        assert active == 0
        tables = set(connection.execute(text(
            "SELECT name FROM sqlite_master WHERE type = 'table'")).scalars())
        assert {"subscriber_tokens", "notification_jobs", "worker_heartbeats"} <= tables
    engine.dispose()
