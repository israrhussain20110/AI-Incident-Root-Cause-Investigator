"""Ingestion router — idempotent chunked log upload, git commits, monitoring alerts, and read APIs."""

from __future__ import annotations

import hashlib
import json
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import async_session_factory, get_db
from models.alert import MonitoringAlert
from models.git_commit import GitCommit
from models.incident import Incident
from models.log_entry import LogEntry
from schemas.alert import AlertBulkIngest, AlertResponse
from schemas.git_commit import GitCommitBulkIngest, GitCommitResponse
from schemas.log_entry import LogBulkIngest, LogEntryResponse
from services.log_parser import LogParser
from services.task_queue import task_queue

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


def _hash_line(line: str) -> str:
    return hashlib.sha256(line.strip().encode("utf-8")).hexdigest()


# ── Log Ingestion & Read ─────────────────────────────────────────────────


@router.get("/logs", response_model=list[LogEntryResponse])
async def list_logs(
    incident_id: str,
    cluster_id: Optional[str] = None,
    level: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[LogEntryResponse]:
    """List ingested log entries (supports cluster drill-down and level filtering)."""
    await _verify_incident(db, incident_id)
    stmt = (
        select(LogEntry)
        .where(LogEntry.incident_id == incident_id)
        .order_by(LogEntry.timestamp.asc().nullslast(), LogEntry.line_number.asc())
    )
    if cluster_id:
        stmt = stmt.where(LogEntry.cluster_id == cluster_id)
    if level:
        stmt = stmt.where(LogEntry.level == level.upper())
    stmt = stmt.limit(limit).offset(offset)
    rows = (await db.execute(stmt)).scalars().all()
    return [LogEntryResponse.model_validate(r) for r in rows]


@router.post("/logs", response_model=dict, status_code=202)
async def ingest_logs_text(
    incident_id: str,
    payload: LogBulkIngest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ingest raw log text or pre-split lines with multiline grouping & deduplication."""
    await _verify_incident(db, incident_id)

    raw_lines: list[str] = []
    if payload.raw_text:
        raw_lines = payload.raw_text.strip().splitlines()
    elif payload.lines:
        raw_lines = payload.lines

    if not raw_lines:
        raise HTTPException(400, "No log data provided")

    grouped = log_parser.group_multiline_logs(raw_lines)

    if len(grouped) > 500:
        task_id = task_queue.submit(
            _process_logs_background, incident_id, grouped
        )
        return {
            "task_id": task_id,
            "status": "queued",
            "line_count": len(grouped),
            "message": f"Processing {len(grouped)} log entries in background",
        }

    count, skipped = await _process_logs(db, incident_id, grouped)
    return {
        "status": "completed",
        "lines_ingested": count,
        "skipped_duplicates": skipped,
        "message": f"Ingested {count} log entries ({skipped} duplicates skipped)",
    }


@router.post("/logs/upload", response_model=dict, status_code=202)
async def ingest_logs_file(
    incident_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Upload a log file for multiline-grouped, deduplicated ingestion."""
    await _verify_incident(db, incident_id)

    content = await file.read()
    text = content.decode("utf-8", errors="replace")
    raw_lines = text.strip().splitlines()

    if not raw_lines:
        raise HTTPException(400, "Empty log file")

    grouped = log_parser.group_multiline_logs(raw_lines)

    if len(grouped) > 500:
        task_id = task_queue.submit(
            _process_logs_background, incident_id, grouped
        )
        return {
            "task_id": task_id,
            "status": "queued",
            "line_count": len(grouped),
            "filename": file.filename,
            "message": f"Processing {len(grouped)} entries from {file.filename} in background",
        }

    count, skipped = await _process_logs(db, incident_id, grouped)
    return {
        "status": "completed",
        "lines_ingested": count,
        "skipped_duplicates": skipped,
        "filename": file.filename,
        "message": f"Ingested {count} log entries from {file.filename} ({skipped} duplicates skipped)",
    }


async def _process_logs(
    db: AsyncSession, incident_id: str, lines: list[str]
) -> tuple[int, int]:
    """Parse and store log lines idempotently using SHA-256 content hashes."""
    existing_res = await db.execute(
        select(LogEntry.content_hash).where(
            LogEntry.incident_id == incident_id,
            LogEntry.content_hash.is_not(None),
        )
    )
    seen_hashes = {row[0] for row in existing_res.all()}

    entries = []
    skipped = 0
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        content_hash = _hash_line(line)
        if content_hash in seen_hashes:
            skipped += 1
            continue
        seen_hashes.add(content_hash)

        parsed = log_parser.parse_line(line)
        entry = LogEntry(
            incident_id=incident_id,
            raw_text=line,
            line_number=i + 1,
            timestamp=parsed.get("timestamp"),
            level=parsed.get("level"),
            source=parsed.get("source"),
            parsed_message=parsed.get("message"),
            content_hash=content_hash,
        )
        entries.append(entry)

    if entries:
        db.add_all(entries)
        await db.flush()
    return len(entries), skipped


async def _process_logs_background(incident_id: str, lines: list[str]) -> dict:
    """Background processing for large log files."""
    async with async_session_factory() as db:
        try:
            count, skipped = await _process_logs(db, incident_id, lines)
            await db.commit()
            return {"lines_ingested": count, "skipped_duplicates": skipped}
        except Exception:
            await db.rollback()
            raise


# ── Git Commit Ingestion & Read ──────────────────────────────────────────


@router.get("/commits", response_model=list[GitCommitResponse])
async def list_commits(
    incident_id: str,
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[GitCommitResponse]:
    await _verify_incident(db, incident_id)
    rows = (
        await db.execute(
            select(GitCommit)
            .where(GitCommit.incident_id == incident_id)
            .order_by(GitCommit.timestamp.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [GitCommitResponse.model_validate(r) for r in rows]


@router.post("/commits", response_model=dict, status_code=201)
async def ingest_commits(
    incident_id: str,
    payload: GitCommitBulkIngest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ingest a list of git commits idempotently (deduplicated by SHA per incident)."""
    await _verify_incident(db, incident_id)

    existing_shas = {
        row[0]
        for row in (
            await db.execute(
                select(GitCommit.sha).where(GitCommit.incident_id == incident_id)
            )
        ).all()
    }

    entries = []
    skipped = 0
    for c in payload.commits:
        if c.sha in existing_shas:
            skipped += 1
            continue
        existing_shas.add(c.sha)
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

    if entries:
        db.add_all(entries)
        await db.flush()
    return {
        "status": "completed",
        "commits_ingested": len(entries),
        "skipped_duplicates": skipped,
        "message": f"Ingested {len(entries)} commits ({skipped} duplicates skipped)",
    }


# ── Alert Ingestion & Read ───────────────────────────────────────────────


@router.get("/alerts", response_model=list[AlertResponse])
async def list_alerts(
    incident_id: str,
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[AlertResponse]:
    await _verify_incident(db, incident_id)
    rows = (
        await db.execute(
            select(MonitoringAlert)
            .where(MonitoringAlert.incident_id == incident_id)
            .order_by(MonitoringAlert.timestamp.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [AlertResponse.model_validate(r) for r in rows]


@router.post("/alerts", response_model=dict, status_code=201)
async def ingest_alerts(
    incident_id: str,
    payload: AlertBulkIngest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ingest monitoring alerts idempotently (deduplicated by name+source+timestamp)."""
    await _verify_incident(db, incident_id)

    existing_fps = {
        row[0]
        for row in (
            await db.execute(
                select(MonitoringAlert.fingerprint).where(
                    MonitoringAlert.incident_id == incident_id,
                    MonitoringAlert.fingerprint.is_not(None),
                )
            )
        ).all()
    }

    entries = []
    skipped = 0
    for a in payload.alerts:
        fp = hashlib.sha256(
            f"{a.alert_name}:{a.source}:{a.timestamp.isoformat()}".encode("utf-8")
        ).hexdigest()[:32]
        if fp in existing_fps:
            skipped += 1
            continue
        existing_fps.add(fp)
        alert = MonitoringAlert(
            incident_id=incident_id,
            alert_name=a.alert_name,
            severity=a.severity,
            source=a.source,
            timestamp=a.timestamp,
            description=a.description,
            metric_value=a.metric_value,
            metric_name=a.metric_name,
            fingerprint=fp,
        )
        entries.append(alert)

    if entries:
        db.add_all(entries)
        await db.flush()
    return {
        "status": "completed",
        "alerts_ingested": len(entries),
        "skipped_duplicates": skipped,
        "message": f"Ingested {len(entries)} alerts ({skipped} duplicates skipped)",
    }
