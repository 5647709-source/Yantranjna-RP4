"""SQLAlchemy engine/session setup. PostgreSQL by default (DATABASE_URL)."""

from __future__ import annotations

import logging
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings

logger = logging.getLogger("verity.db")


class Base(DeclarativeBase):
    pass


def _build_engine(url: str):
    if url.startswith("sqlite"):
        # Only used by the pytest suite (in-memory SQLite shared across threads).
        return create_engine(
            url, connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
    # Short connect timeout so /health reports an unreachable DB quickly instead of hanging.
    return create_engine(url, pool_pre_ping=True, future=True, connect_args={"connect_timeout": 3})


engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

_initialized = False


def init_db() -> bool:
    """Create tables if they do not exist. Returns False if the DB is unreachable."""
    global _initialized
    from app import models  # noqa: F401  (register models on Base.metadata)

    try:
        Base.metadata.create_all(bind=engine)
        _initialized = True
        return True
    except Exception as exc:  # pragma: no cover - depends on external DB
        logger.error("Database initialization failed: %s", exc.__class__.__name__)
        return False


def db_is_reachable() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def get_db() -> Iterator[Session]:
    if not _initialized:
        init_db()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
