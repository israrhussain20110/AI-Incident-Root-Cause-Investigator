"""
Async SQLAlchemy database engine, session factory, and declarative Base.
Uses UUID primary keys throughout for production readiness.
Configures SQLite WAL mode + busy_timeout for safe concurrent access.
"""

from __future__ import annotations

import uuid
from typing import AsyncGenerator

from sqlalchemy import MetaData, event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from config import settings

# Naming convention for constraints — keeps Alembic migrations portable
convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models."""

    metadata = MetaData(naming_convention=convention)


engine = create_async_engine(
    settings.database_url,
    echo=False,
    future=True,
)


if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency — yields an async session, auto-closes on exit."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# Additive column upgrades for existing SQLite dev databases without Alembic runs
_SQLITE_MIGRATIONS: list[tuple[str, str, str]] = [
    ("incidents", "group_key", "VARCHAR(300)"),
    ("incidents", "repo_name", "VARCHAR(300)"),
    ("log_entries", "content_hash", "VARCHAR(64)"),
    ("monitoring_alerts", "fingerprint", "VARCHAR(200)"),
    ("root_cause_hypotheses", "feedback_status", "VARCHAR(30)"),
    ("root_cause_hypotheses", "feedback_note", "TEXT"),
    ("root_cause_hypotheses", "feedback_at", "DATETIME"),
]


async def _ensure_sqlite_columns(conn) -> None:
    for table, column, col_type in _SQLITE_MIGRATIONS:
        result = await conn.execute(text(f"PRAGMA table_info({table})"))
        existing = {row[1] for row in result.fetchall()}
        if existing and column not in existing:
            await conn.execute(
                text(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
            )


async def init_db() -> None:
    """Create all tables and apply safe additive migrations for SQLite."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if settings.database_url.startswith("sqlite"):
            await _ensure_sqlite_columns(conn)


def generate_uuid() -> str:
    """Generate a UUID4 string for use as a primary key."""
    return str(uuid.uuid4())
