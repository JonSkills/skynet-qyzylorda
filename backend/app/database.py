"""Database setup: SQLAlchemy engine, session factory, Base."""
import logging

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

logger = logging.getLogger("skynet.db")

# SQLite: allow use from multiple threads (FastAPI workers + sim engine)
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_columns() -> None:
    """Safely add new columns to existing SQLite tables without losing data."""
    if not settings.database_url.startswith("sqlite"):
        return
    migrations = [
        ("dispatches", "route_mode", "VARCHAR(24) DEFAULT 'optimal'"),
        ("dispatches", "route_id", "INTEGER"),
    ]
    with engine.begin() as conn:
        for table, col, col_def in migrations:
            cols = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()}
            if col not in cols:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}"))
                logger.info("Migrated %s.%s", table, col)


def init_db() -> None:
    """Create tables and seed demo data (idempotent)."""
    from . import models  # noqa: F401  (register mappings)
    from .seed import seed_demo_data

    Base.metadata.create_all(bind=engine)
    _ensure_columns()
    seed_demo_data()
    logger.info("Database initialized: %s", settings.database_url)
