"""
Webhook receivers for automated incident data ingestion.
Supports GitHub push events and Prometheus AlertManager notifications.
All webhooks are secured via HMAC-SHA256 signature verification.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db, async_session_factory
from middleware import verify_webhook_signature
from models.incident import Incident, IncidentSeverity, IncidentStatus
from models.git_commit import GitCommit
from models.alert import MonitoringAlert
from services.task_queue import task_queue

logger = structlog.get_logger()

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


# ── GitHub Push Webhook ──────────────────────────────────────────────────

@router.post("/github", status_code=201)
async def github_push_webhook(
    body: bytes = Depends(verify_webhook_signature),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Receive GitHub push events. Auto-ingest commits into the most recent
    open/investigating incident, or store them for later association.
    """
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(400, "Invalid JSON payload")

    # Only process push events
    commits_data = payload.get("commits", [])
    if not commits_data:
        return {"status": "skipped", "reason": "No commits in payload"}

    repo_name = payload.get("repository", {}).get("full_name", "unknown")

    # Find the most recent open or investigating incident
    result = await db.execute(
        select(Incident)
        .where(Incident.status.in_([IncidentStatus.OPEN, IncidentStatus.INVESTIGATING]))
        .order_by(Incident.created_at.desc())
        .limit(1)
    )
    incident = result.scalar_one_or_none()

    if not incident:
        logger.info("webhook_github_no_active_incident", repo=repo_name)
        return {
            "status": "skipped",
            "reason": "No active incident to associate commits with",
        }

    # Ingest commits
    ingested = []
    for c in commits_data:
        files = c.get("added", []) + c.get("modified", []) + c.get("removed", [])
        commit = GitCommit(
            incident_id=incident.id,
            sha=c.get("id", "")[:40],
            author=c.get("author", {}).get("email", "unknown"),
            message=c.get("message", ""),
            timestamp=_parse_iso(c.get("timestamp")),
            files_changed=json.dumps(files) if files else None,
        )
        db.add(commit)
        ingested.append(commit.sha[:7])

    await db.flush()
    logger.info(
        "webhook_github_ingested",
        incident_id=incident.id,
        repo=repo_name,
        commits=len(ingested),
    )

    return {
        "status": "ingested",
        "incident_id": incident.id,
        "commits_ingested": len(ingested),
        "shas": ingested,
    }


# ── Prometheus AlertManager Webhook ──────────────────────────────────────

@router.post("/alertmanager", status_code=201)
async def alertmanager_webhook(
    body: bytes = Depends(verify_webhook_signature),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Receive Prometheus AlertManager notifications.
    Auto-creates incidents for critical/warning alerts and triggers analysis.
    """
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(400, "Invalid JSON payload")

    alerts = payload.get("alerts", [])
    if not alerts:
        return {"status": "skipped", "reason": "No alerts in payload"}

    created_incidents: list[tuple[str, datetime]] = []
    ingested_alerts: int = 0

    for alert_data in alerts:
        status = alert_data.get("status", "firing")
        if status != "firing":
            continue

        labels = alert_data.get("labels", {})
        annotations = alert_data.get("annotations", {})
        severity = labels.get("severity", "warning").lower()

        # Map to our severity model
        severity_map = {
            "critical": IncidentSeverity.P1,
            "warning": IncidentSeverity.P2,
            "info": IncidentSeverity.P3,
        }
        incident_severity = severity_map.get(severity, IncidentSeverity.P3)

        alert_name = labels.get("alertname", "Unknown Alert")
        source = labels.get("instance", labels.get("job", "alertmanager"))
        description = annotations.get("description", annotations.get("summary", ""))
        starts_at = _parse_iso(
            alert_data.get("startsAt", datetime.now(timezone.utc).isoformat())
        ) or datetime.now(timezone.utc)

        # Check for existing open incident with same title
        result = await db.execute(
            select(Incident)
            .where(
                Incident.title == f"[Alert] {alert_name}",
                Incident.status.in_([IncidentStatus.OPEN, IncidentStatus.INVESTIGATING]),
            )
            .limit(1)
        )
        incident = result.scalar_one_or_none()

        if not incident:
            incident = Incident(
                title=f"[Alert] {alert_name}",
                description=f"Auto-created from AlertManager: {description}",
                severity=incident_severity,
                status=IncidentStatus.OPEN,
            )
            db.add(incident)
            await db.flush()
            created_incidents.append((incident.id, starts_at))
            logger.info(
                "webhook_alertmanager_incident_created",
                incident_id=incident.id,
                alert=alert_name,
            )

        # Ingest the alert
        alert_severity = severity if severity in ("critical", "warning", "info") else "warning"
        monitoring_alert = MonitoringAlert(
            incident_id=incident.id,
            alert_name=alert_name,
            severity=alert_severity,
            source=source,
            timestamp=starts_at,
            description=description,
        )
        db.add(monitoring_alert)
        ingested_alerts += 1

    await db.flush()

    # Auto-enrich newly created incidents with connector data + trigger analysis
    triggered_tasks: list[str] = []
    for incident_id, incident_time in created_incidents:
        task_id = task_queue.submit(
            _enrich_and_analyze, incident_id, incident_time
        )
        triggered_tasks.append(task_id)
        logger.info(
            "webhook_alertmanager_auto_pipeline",
            incident_id=incident_id,
            task_id=task_id,
        )

    return {
        "status": "processed",
        "incidents_created": len(created_incidents),
        "alerts_ingested": ingested_alerts,
        "analysis_tasks": triggered_tasks,
    }


# ── Auto-Enrichment Pipeline ────────────────────────────────────────────

async def _enrich_and_analyze(
    incident_id: str,
    incident_time: Optional[datetime] = None,
) -> dict:
    """
    Full autonomous pipeline:
    1. Pull logs from Elasticsearch/Loki and recent commits from GitHub concurrently
    2. Ingest both into the incident
    3. Run the RCA analysis
    """
    from services.connectors.log_connector import LogConnector
    from services.connectors.github_connector import GitHubConnector
    from services.log_parser import LogParser
    from models.log_entry import LogEntry
    from routers.analysis import _run_analysis

    log_conn = LogConnector()
    gh_conn = GitHubConnector()
    parser = LogParser()
    target_time = incident_time or datetime.now(timezone.utc)

    enrichment_stats = {"logs_pulled": 0, "commits_pulled": 0}

    async def _pull_logs() -> list[str]:
        if not log_conn.is_configured:
            return []
        try:
            return await log_conn.fetch_logs(target_time)
        except Exception as e:
            logger.error("auto_enrichment_logs_failed", error=str(e))
            return []

    async def _pull_commits() -> list[dict]:
        if not gh_conn.is_configured:
            return []
        try:
            return await gh_conn.fetch_recent_commits(target_time)
        except Exception as e:
            logger.error("auto_enrichment_commits_failed", error=str(e))
            return []

    log_lines, commits = await asyncio.gather(_pull_logs(), _pull_commits())

    async with async_session_factory() as db:
        for i, line in enumerate(log_lines):
            parsed = parser.parse_line(line)
            entry = LogEntry(
                incident_id=incident_id,
                raw_text=line,
                line_number=i + 1,
                timestamp=parsed.get("timestamp"),
                level=parsed.get("level"),
                source=parsed.get("source") or "external-connector",
                parsed_message=parsed.get("message"),
            )
            db.add(entry)
        enrichment_stats["logs_pulled"] = len(log_lines)

        for c in commits:
            commit = GitCommit(
                incident_id=incident_id,
                sha=c["sha"][:40],
                author=c["author"],
                message=c["message"],
                timestamp=_parse_iso(c.get("timestamp")) or target_time,
                files_changed=json.dumps(c.get("files_changed", [])),
                diff_summary=c.get("diff_summary"),
            )
            db.add(commit)
        enrichment_stats["commits_pulled"] = len(commits)

        await db.commit()

    logger.info(
        "auto_enrichment_completed",
        incident_id=incident_id,
        **enrichment_stats,
    )

    # Run full analysis pipeline
    analysis_result = await _run_analysis(incident_id)
    return {**enrichment_stats, **analysis_result}


# ── Helpers ──────────────────────────────────────────────────────────────

def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    """Best-effort ISO timestamp parsing."""
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return datetime.now(timezone.utc)
