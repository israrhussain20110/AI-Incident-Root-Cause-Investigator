"""Ingestion router — chunked log upload, git commits, and monitoring alerts."""

from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.incident import Incident
from models.log_entry import LogEntry
from models.git_commit import GitCommit
from models.alert import MonitoringAlert
from schemas.log_entry import LogBulkIngest, LogEntryResponse
from schemas.git_commit import GitCommitBulkIngest, GitCommitResponse
from schemas.alert import AlertBulkIngest, AlertResponse
from services.log_parser import LogParser
from services.task_queue import task_queue, TaskStatus

router = APIRouter(prefix="/incidents/{incident_id}", tags=["ingestion"])

log_parser = LogParser()


async def _verify_incident(db: AsyncSession, incident_id: str) -> Incident:
    result = await db.execute(
        select(Incident).where(Incident.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(404, f"Incident {incident_id} not found")
    return incident


# ── Log Ingestion ────────────────────────────────────────────────────────


@router.post("/logs", response_model=dict, status_code=202)
async def ingest_logs_text(
    incident_id: str,
    payload: LogBulkIngest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ingest raw log text or pre-split lines. Parses and stores structured entries."""
    await _verify_incident(db, incident_id)

    lines: list[str] = []
    if payload.raw_text:
        lines = payload.raw_text.strip().splitlines()
    elif payload.lines:
        lines = payload.lines

    if not lines:
        raise HTTPException(400, "No log data provided")

    # Process in background for large payloads
    if len(lines) > 500:
        task_id = task_queue.submit(
            _process_logs_background, incident_id, lines
        )
        return {
            "task_id": task_id,
            "status": "queued",
            "line_count": len(lines),
            "message": f"Processing {len(lines)} log lines in background",
        }

    # Immediate processing for small payloads
    count = await _process_logs(db, incident_id, lines)
    return {
        "status": "completed",
        "lines_ingested": count,
        "message": f"Ingested {count} log entries",
    }


@router.post("/logs/upload", response_model=dict, status_code=202)
async def ingest_logs_file(
    incident_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Upload a log file for ingestion."""
    await _verify_incident(db, incident_id)

    content = await file.read()
    text = content.decode("utf-8", errors="replace")
    lines = text.strip().splitlines()

    if not lines:
        raise HTTPException(400, "Empty log file")

    if len(lines) > 500:
        task_id = task_queue.submit(
            _process_logs_background, incident_id, lines
        )
        return {
            "task_id": task_id,
            "status": "queued",
            "line_count": len(lines),
            "filename": file.filename,
            "message": f"Processing {len(lines)} lines from {file.filename} in background",
        }

    count = await _process_logs(db, incident_id, lines)
    return {
        "status": "completed",
        "lines_ingested": count,
        "filename": file.filename,
        "message": f"Ingested {count} log entries from {file.filename}",
    }


async def _process_logs(
    db: AsyncSession, incident_id: str, lines: list[str]
) -> int:
    """Parse and store log lines."""
    entries = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        parsed = log_parser.parse_line(line)
        entry = LogEntry(
            incident_id=incident_id,
            raw_text=line,
            line_number=i + 1,
            timestamp=parsed.get("timestamp"),
            level=parsed.get("level"),
            source=parsed.get("source"),
            parsed_message=parsed.get("message"),
        )
        entries.append(entry)

    db.add_all(entries)
    await db.flush()
    return len(entries)


async def _process_logs_background(incident_id: str, lines: list[str]) -> dict:
    """Background processing for large log files."""
    from database import async_session_factory

    async with async_session_factory() as db:
        try:
            count = await _process_logs(db, incident_id, lines)
            await db.commit()
            return {"lines_ingested": count}
        except Exception as e:
            await db.rollback()
            raise


# ── Git Commit Ingestion ─────────────────────────────────────────────────


@router.post("/commits", response_model=dict, status_code=201)
async def ingest_commits(
    incident_id: str,
    payload: GitCommitBulkIngest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ingest a list of git commits."""
    await _verify_incident(db, incident_id)

    entries = []
    for c in payload.commits:
        commit = GitCommit(
            incident_id=incident_id,
            sha=c.sha,
            author=c.author,
            message=c.message,
            timestamp=c.timestamp,
            files_changed=json.dumps(c.files_changed) if c.files_changed else None,
            diff_summary=c.diff_summary,
        )
        entries.append(commit)

    db.add_all(entries)
    await db.flush()
    return {
        "status": "completed",
        "commits_ingested": len(entries),
        "message": f"Ingested {len(entries)} commits",
    }


# ── Alert Ingestion ─────────────────────────────────────────────────────


@router.post("/alerts", response_model=dict, status_code=201)
async def ingest_alerts(
    incident_id: str,
    payload: AlertBulkIngest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ingest a list of monitoring alerts."""
    await _verify_incident(db, incident_id)

    entries = []
    for a in payload.alerts:
        alert = MonitoringAlert(
            incident_id=incident_id,
            alert_name=a.alert_name,
            severity=a.severity,
            source=a.source,
            timestamp=a.timestamp,
            description=a.description,
            metric_value=a.metric_value,
            metric_name=a.metric_name,
        )
        entries.append(alert)

    db.add_all(entries)
    await db.flush()
    return {
        "status": "completed",
        "alerts_ingested": len(entries),
        "message": f"Ingested {len(entries)} alerts",
    }
