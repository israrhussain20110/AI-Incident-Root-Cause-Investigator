"""
AI Incident Root Cause Investigator — FastAPI Application Entry Point.
"""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import settings


# ── Structured logging ───────────────────────────────────────────────────

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer()
        if settings.log_level == "debug"
        else structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(
        {"debug": 10, "info": 20, "warning": 30, "error": 40}.get(
            settings.log_level, 20
        )
    ),
)

logger = structlog.get_logger()


# ── Lifespan ─────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("starting_up", version="1.0.0", env=settings.app_env)

    # Fail closed in production if critical auth secrets are missing
    if settings.app_env.lower() == "production":
        missing = []
        if not settings.api_key:
            missing.append("API_KEY")
        if not settings.webhook_secret:
            missing.append("WEBHOOK_SECRET")
        if missing:
            raise RuntimeError(
                f"Production startup refused: missing required security env var(s): {', '.join(missing)}"
            )

    # Ensure data directory exists
    settings.data_dir

    # Initialize database tables
    from database import init_db
    await init_db()
    logger.info("database_initialized")

    yield

    logger.info("shutting_down")


# ── App ──────────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI Incident Root Cause Investigator",
    description=(
        "AI-powered system for engineering teams that ingests logs, Git commits, "
        "and monitoring alerts, reconstructs event timelines, and suggests "
        "probable root causes using NLP and RAG."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# ── Security Middleware (order matters: outermost first) ─────────────────

from middleware import (
    APIKeyMiddleware,
    RateLimitMiddleware,
    SecureHeadersMiddleware,
    BodySizeLimitMiddleware,
)
from middleware.metrics import MetricsMiddleware

# Prometheus metrics collection
app.add_middleware(MetricsMiddleware)

# Secure headers on every response
app.add_middleware(SecureHeadersMiddleware)

# Reject oversized request bodies (10 MB)
app.add_middleware(BodySizeLimitMiddleware)

# Rate limiting per IP
app.add_middleware(
    RateLimitMiddleware,
    max_requests=settings.rate_limit_per_minute,
    window_seconds=60,
)

# API key authentication
app.add_middleware(APIKeyMiddleware)

# CORS — locked to configured origins
_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Routers ──────────────────────────────────────────────────────────────

from routers.health import router as health_router
from routers.incidents import router as incidents_router
from routers.ingestion import router as ingestion_router
from routers.analysis import router as analysis_router
from routers.webhooks import router as webhooks_router
from routers.integrations import router as integrations_router

app.include_router(health_router)
app.include_router(incidents_router, prefix="/api/v1")
app.include_router(ingestion_router, prefix="/api/v1")
app.include_router(analysis_router, prefix="/api/v1")
app.include_router(webhooks_router, prefix="/api/v1")
app.include_router(integrations_router, prefix="/api/v1")


# ── Task status endpoint ─────────────────────────────────────────────────

from services.task_queue import task_queue


@app.get("/api/v1/tasks/{task_id}")
async def get_task_status(task_id: str) -> dict:
    """Poll background task status."""
    info = task_queue.get_status(task_id)
    if not info:
        return JSONResponse(status_code=404, content={"error": "Task not found"})
    return info.to_dict()


# ── Incident resolution with memory loop ──────────────────────────────────

from fastapi import Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from database import get_db
from schemas.incident import IncidentResolve


@app.post("/api/v1/incidents/{incident_id}/resolve-and-learn")
async def resolve_and_learn(
    incident_id: str,
    payload: Optional[IncidentResolve] = Body(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Resolve incident AND trigger the memory learning loop."""
    import json
    from sqlalchemy import select
    from models.incident import Incident, IncidentStatus
    from services.embedding_service import EmbeddingService
    from services.vector_store import get_vector_store
    from services.incident_summarizer import IncidentSummarizer
    from datetime import datetime, timezone

    result = await db.execute(
        select(Incident).where(Incident.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        return JSONResponse(status_code=404, content={"error": "Incident not found"})

    incident.status = IncidentStatus.RESOLVED
    incident.resolved_at = datetime.now(timezone.utc)
    if payload is not None:
        incident.fix_applied = payload.fix_applied
        incident.affected_services = json.dumps(payload.affected_services)
    await db.flush()

    # Trigger memory loop
    summarizer = IncidentSummarizer(
        embedding_service=EmbeddingService(),
        vector_store=get_vector_store(),
    )
    postmortem = await summarizer.summarize_and_store(db, incident_id)

    return {
        "status": "resolved",
        "incident_id": incident_id,
        "postmortem": postmortem,
        "message": "Incident resolved and postmortem stored in knowledge base.",
    }


# ── Root ─────────────────────────────────────────────────────────────────

@app.get("/")
async def root() -> dict:
    return {
        "name": "AI Incident Root Cause Investigator",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }
