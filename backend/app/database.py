"""Database setup: SQLAlchemy engine, session factory, Base."""
import logging

from sqlalchemy import create_engine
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


def init_db() -> None:
    """Create tables and seed demo data (idempotent)."""
    from . import models  # noqa: F401  (register mappings)
    from .seed import seed_demo_data

    Base.metadata.create_all(bind=engine)
    seed_demo_data()
    logger.info("Database initialized: %s", settings.database_url)
