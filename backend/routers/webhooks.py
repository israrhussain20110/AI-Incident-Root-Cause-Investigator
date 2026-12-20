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
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import async_session_factory, get_db
from middleware import verify_webhook_signature
from models.alert import MonitoringAlert
from models.git_commit import GitCommit
from models.incident import Incident, IncidentSeverity, IncidentStatus
from services.notifier import send_slack_notification
from services.task_queue import task_queue

logger = structlog.get_logger()

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


# ── GitHub Push Webhook ──────────────────────────────────────────────────

@router.post("/github", status_code=201)
async def github_push_webhook(
    request: Request,
    body: bytes = Depends(verify_webhook_signature),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Receive GitHub push events. Auto-ingest commits (deduplicated by SHA) into
    the matching repo/service active incident, falling back to the latest active incident.
    """
    event_type = request.headers.get("X-GitHub-Event")
    if event_type and event_type != "push":
        return {"status": "skipped", "reason": f"Ignored event type: {event_type}"}

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(400, "Invalid JSON payload")

    commits_data = payload.get("commits", [])
    if not commits_data:
        return {"status": "skipped", "reason": "No commits in payload"}

    repo_name = payload.get("repository", {}).get("full_name", "unknown")

    # Prefer active incident matching this repo or its mapped services
    incident = await _find_incident_for_repo(db, repo_name)
    if not incident:
        logger.info("webhook_github_no_active_incident", repo=repo_name)
        return {
            "status": "skipped",
            "reason": "No active incident to associate commits with",
        }

    existing_shas = {
        row[0]
        for row in (
            await db.execute(
                select(GitCommit.sha).where(GitCommit.incident_id == incident.id)
            )
        ).all()
    }

    ingested = []
    skipped = 0
    for c in commits_data:
        sha = c.get("id", "")[:40]
        if not sha or sha in existing_shas:
            skipped += 1
            continue
        existing_shas.add(sha)

        files = c.get("added", []) + c.get("modified", []) + c.get("removed", [])
        commit = GitCommit(
            incident_id=incident.id,
            sha=sha,
            author=c.get("author", {}).get("email", "unknown"),
            message=c.get("message", ""),
            timestamp=_parse_iso(c.get("timestamp")) or datetime.now(timezone.utc),
            files_changed=json.dumps(files) if files else None,
        )
        db.add(commit)
        ingested.append(sha[:7])

    await db.flush()
    logger.info(
        "webhook_github_ingested",
        incident_id=incident.id,
        repo=repo_name,
        commits=len(ingested),
        skipped=skipped,
    )

    return {
        "status": "ingested",
        "incident_id": incident.id,
        "repo": repo_name,
        "commits_ingested": len(ingested),
        "skipped_duplicates": skipped,
        "shas": ingested,
    }


async def _find_incident_for_repo(db: AsyncSession, repo_name: str) -> Optional[Incident]:
    """Match an active incident by repo_name, mapped service name, or latest active."""
    active_statuses = [IncidentStatus.OPEN, IncidentStatus.INVESTIGATING]

    # 1. Exact repo_name match
    res = await db.execute(
        select(Incident)
        .where(Incident.repo_name == repo_name, Incident.status.in_(active_statuses))
        .order_by(Incident.created_at.desc())
        .limit(1)
    )
    inc = res.scalar_one_or_none()
    if inc:
        return inc

    # 2. Match via github_repo_services mapping
    mapped_services: list[str] = []
    if settings.github_repo_services:
        try:
            mapping = json.loads(settings.github_repo_services)
            if isinstance(mapping, dict):
                mapped_services = [str(s).lower() for s in mapping.get(repo_name, [])]
        except (json.JSONDecodeError, TypeError):
            pass

    all_active = (
        await db.execute(
            select(Incident)
            .where(Incident.status.in_(active_statuses))
            .order_by(Incident.created_at.desc())
        )
    ).scalars().all()

    if mapped_services:
        for candidate in all_active:
            text_blob = f"{candidate.title} {candidate.description} {candidate.affected_services or ''}".lower()
            if any(svc in text_blob for svc in mapped_services):
                return candidate

    # 3. Fallback: most recent active incident
    return all_active[0] if all_active else None


# ── Prometheus AlertManager Webhook ──────────────────────────────────────

@router.post("/alertmanager", status_code=201)
async def alertmanager_webhook(
    body: bytes = Depends(verify_webhook_signature),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Receive Prometheus AlertManager notifications.
    - Deduplicates firing alerts by groupKey/fingerprint (falling back to alert title).
    - Auto-creates incidents and launches concurrent enrichment + analysis.
    - Auto-resolves matching incidents when alerts arrive with status == 'resolved'.
    """
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(400, "Invalid JSON payload")

    alerts = payload.get("alerts", [])
    if not alerts:
        return {"status": "skipped", "reason": "No alerts in payload"}

    payload_group_key = payload.get("groupKey")
    created_incidents: list[tuple[str, datetime, str, str]] = []
    resolved_incidents: list[str] = []
    ingested_alerts = 0
    skipped_duplicates = 0

    for alert_data in alerts:
        status = alert_data.get("status", "firing")
        labels = alert_data.get("labels", {})
        annotations = alert_data.get("annotations", {})
        alert_name = labels.get("alertname", "Unknown Alert")
        fingerprint = alert_data.get("fingerprint") or payload_group_key

        if status == "resolved":
            incident = await _find_open_alert_incident(db, alert_name, fingerprint)
            if incident:
                incident.status = IncidentStatus.RESOLVED
                incident.resolved_at = datetime.now(timezone.utc)
                resolved_incidents.append(incident.id)
                logger.info(
                    "webhook_alertmanager_incident_resolved",
                    incident_id=incident.id,
                    alert=alert_name,
                )
            continue

        if status != "firing":
            continue

        severity = labels.get("severity", "warning").lower()
        severity_map = {
            "critical": IncidentSeverity.P1,
            "warning": IncidentSeverity.P2,
            "info": IncidentSeverity.P3,
        }
        incident_severity = severity_map.get(severity, IncidentSeverity.P3)
        source = labels.get("instance", labels.get("job", "alertmanager"))
        description = annotations.get("description", annotations.get("summary", ""))
        starts_at = _parse_iso(
            alert_data.get("startsAt", datetime.now(timezone.utc).isoformat())
        ) or datetime.now(timezone.utc)

        incident = await _find_open_alert_incident(db, alert_name, fingerprint)
        if not incident:
            incident = Incident(
                title=f"[Alert] {alert_name}",
                description=f"Auto-created from AlertManager: {description}",
                severity=incident_severity,
                status=IncidentStatus.OPEN,
                group_key=fingerprint,
            )
            db.add(incident)
            await db.flush()
            created_incidents.append(
                (incident.id, starts_at, incident.title, incident_severity.value)
            )
            logger.info(
                "webhook_alertmanager_incident_created",
                incident_id=incident.id,
                alert=alert_name,
                group_key=fingerprint,
            )

        # Deduplicate repeated alerts for the same incident
        if fingerprint:
            dup_res = await db.execute(
                select(MonitoringAlert).where(
                    MonitoringAlert.incident_id == incident.id,
                    MonitoringAlert.fingerprint == fingerprint,
                    MonitoringAlert.timestamp == starts_at,
                )
            )
            if dup_res.scalar_one_or_none():
                skipped_duplicates += 1
                continue

        alert_severity = severity if severity in ("critical", "warning", "info") else "warning"
        monitoring_alert = MonitoringAlert(
            incident_id=incident.id,
            alert_name=alert_name,
            severity=alert_severity,
            source=source,
            timestamp=starts_at,
            description=description,
            fingerprint=fingerprint,
        )
        db.add(monitoring_alert)
        ingested_alerts += 1

    await db.flush()

    triggered_tasks: list[str] = []
    for incident_id, incident_time, title, sev_val in created_incidents:
        await send_slack_notification(
            title=title,
            summary="Incident auto-created from AlertManager webhook; enrichment & RCA queued.",
            severity=sev_val,
        )
        task_id = task_queue.submit(_enrich_and_analyze, incident_id, incident_time)
        triggered_tasks.append(task_id)
        logger.info(
            "webhook_alertmanager_auto_pipeline",
            incident_id=incident_id,
            task_id=task_id,
        )

    return {
        "status": "processed",
        "incidents_created": len(created_incidents),
        "incidents_resolved": len(resolved_incidents),
        "alerts_ingested": ingested_alerts,
        "skipped_duplicates": skipped_duplicates,
        "analysis_tasks": triggered_tasks,
    }


async def _find_open_alert_incident(
    db: AsyncSession, alert_name: str, group_key: Optional[str]
) -> Optional[Incident]:
    active_statuses = [IncidentStatus.OPEN, IncidentStatus.INVESTIGATING, IncidentStatus.ANALYZED]
    if group_key:
        res = await db.execute(
            select(Incident)
            .where(Incident.group_key == group_key, Incident.status.in_(active_statuses))
            .order_by(Incident.created_at.desc())
            .limit(1)
        )
        inc = res.scalar_one_or_none()
        if inc:
            return inc

    res = await db.execute(
        select(Incident)
        .where(
            Incident.title == f"[Alert] {alert_name}",
            Incident.status.in_(active_statuses),
        )
        .order_by(Incident.created_at.desc())
        .limit(1)
    )
    return res.scalar_one_or_none()


# ── Auto-Enrichment Pipeline ────────────────────────────────────────────

async def _enrich_and_analyze(
    incident_id: str,
    incident_time: Optional[datetime] = None,
) -> dict:
    """
    Full autonomous pipeline:
    1. Pull logs from Elasticsearch/Loki and recent commits from GitHub concurrently
    2. Parse (with multiline stack-trace grouping) and ingest both into the incident
    3. Run the RCA analysis
    """
    from models.log_entry import LogEntry
    from routers.analysis import _run_analysis
    from services.connectors.github_connector import GitHubConnector
    from services.connectors.log_connector import LogConnector
    from services.log_parser import LogParser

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
    grouped_logs = parser.group_multiline_logs(log_lines)

    async with async_session_factory() as db:
        for i, line in enumerate(grouped_logs):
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
        enrichment_stats["logs_pulled"] = len(grouped_logs)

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

    analysis_result = await _run_analysis(incident_id)
    return {**enrichment_stats, **analysis_result}


# ── Helpers ──────────────────────────────────────────────────────────────

def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    """Best-effort ISO timestamp parsing."""
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, AttributeError):
        return datetime.now(timezone.utc)
