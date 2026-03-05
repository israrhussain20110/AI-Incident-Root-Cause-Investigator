"""
Shared test fixtures for the IRCA backend test suite.
Provides in-memory async database, sample incidents, and mock services.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base

# ── In-memory test database ──────────────────────────────────────────────

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(TEST_DB_URL, echo=False)
test_session_factory = async_sessionmaker(
    test_engine, class_=AsyncSession, expire_on_commit=False
)


@pytest_asyncio.fixture
async def db() -> AsyncGenerator[AsyncSession, None]:
    """Provide an isolated, in-memory database session per test."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with test_session_factory() as session:
        yield session
        await session.rollback()

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def client(db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an httpx AsyncClient wired to the FastAPI app with test DB."""
    from main import app
    from database import get_db

    async def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


# ── Sample Data Factories ────────────────────────────────────────────────

def make_incident_id() -> str:
    return str(uuid.uuid4())


def make_timestamp(minutes_ago: int = 0) -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)


@pytest_asyncio.fixture
async def sample_incident(db: AsyncSession) -> dict:
    """Create a sample incident with logs, commits, and alerts."""
    from models.incident import Incident
    from models.log_entry import LogEntry
    from models.git_commit import GitCommit
    from models.alert import MonitoringAlert

    incident = Incident(
        title="Auth Service Timeout",
        description="Users reporting login failures due to database timeouts.",
        severity="P1",
    )
    db.add(incident)
    await db.flush()

    # Add log entries
    base_time = make_timestamp(30)
    for i, msg in enumerate([
        "[ERROR] Connection pool exhausted: max_connections=10",
        "[ERROR] Database query timeout after 30s on auth_users table",
        "[ERROR] Connection pool exhausted: max_connections=10",
        "[WARN] Retry attempt 3/3 failed for auth_users lookup",
        "[ERROR] Login endpoint returned 500: DB connection failed",
        "[INFO] Health check passed for auth-service",
        "[ERROR] Connection pool exhausted: max_connections=10",
    ]):
        level = "ERROR" if "ERROR" in msg else ("WARN" if "WARN" in msg else "INFO")
        entry = LogEntry(
            incident_id=incident.id,
            raw_text=msg,
            level=level,
            timestamp=base_time + timedelta(seconds=i * 15),
            source="auth-service",
            line_number=i + 1,
        )
        db.add(entry)

    # Add commit
    commit = GitCommit(
        incident_id=incident.id,
        sha="a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
        author="dev@example.com",
        message="fix: reduce max_connections from 100 to 10 for cost savings",
        timestamp=base_time - timedelta(minutes=5),
        files_changed='["config/database.yml", "src/db/pool.py"]',
    )
    db.add(commit)

    # Add alert
    alert = MonitoringAlert(
        incident_id=incident.id,
        alert_name="HighDBLatency",
        severity="critical",
        source="prometheus",
        timestamp=base_time + timedelta(minutes=2),
        description="Database latency exceeded 5s threshold",
    )
    db.add(alert)

    await db.flush()

    return {
        "incident_id": incident.id,
        "incident": incident,
        "base_time": base_time,
    }
