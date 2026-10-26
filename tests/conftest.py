"""Keep pytest away from a developer's or deployment's configured database."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


_test_database = Path(tempfile.gettempdir()) / f"heatshield-tests-{os.getpid()}.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_test_database.as_posix()}"
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
