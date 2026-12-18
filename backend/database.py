"""SQLAlchemy database setup; DATABASE_URL can point at SQLite or PostgreSQL."""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from .settings import settings


class Base(DeclarativeBase):
    pass


DATABASE_URL = settings.database_url
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.removeprefix("postgres://")
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.removeprefix("postgresql://")
if DATABASE_URL.startswith("postgresql+"):
    # Supabase's Vercel integration appends a `supa` tracking query option,
    # which psycopg does not recognize as a connection parameter.
    parsed_url = urlsplit(DATABASE_URL)
    safe_query = [(key, value) for key, value in parse_qsl(parsed_url.query, keep_blank_values=True) if key != "supa"]
    DATABASE_URL = urlunsplit(parsed_url._replace(query=urlencode(safe_query)))
engine = create_engine(DATABASE_URL, connect_args={
    "check_same_thread": False, "timeout": 30
} if DATABASE_URL.startswith("sqlite") else {})
if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _configure_sqlite_connection(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
