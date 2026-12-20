"""Incident CRUD router."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database import get_db
from models.incident import Incident, IncidentSeverity, IncidentStatus
from models.log_entry import LogEntry
from models.git_commit import GitCommit
from models.alert import MonitoringAlert
from models.hypothesis import RootCauseHypothesis
from schemas.incident import (
    IncidentCreate,
    IncidentListResponse,
    IncidentResolve,
    IncidentResponse,
    IncidentUpdate,
)

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post("", response_model=IncidentResponse, status_code=201)
async def create_incident(
    payload: IncidentCreate,
    db: AsyncSession = Depends(get_db),
) -> Incident:
    incident = Incident(
        title=payload.title,
        description=payload.description,
        severity=payload.severity,
    )
    db.add(incident)
    await db.flush()
    await db.refresh(incident)
    return _to_response(incident)


@router.get("", response_model=list[IncidentListResponse])
async def list_incidents(
    status: Optional[IncidentStatus] = None,
    severity: Optional[IncidentSeverity] = None,
    search: Optional[str] = Query(None, max_length=200),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list:
    stmt = select(Incident).order_by(Incident.created_at.desc())
    if status:
        stmt = stmt.where(Incident.status == status)
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(Incident.title.ilike(like) | Incident.description.ilike(like))
    stmt = stmt.limit(limit).offset(offset)
    result = await db.execute(stmt)
    incidents = result.scalars().all()

    response = []
    if not incidents:
        return response

    counts_map = await _get_bulk_counts(db, [inc.id for inc in incidents])
    for inc in incidents:
        counts = counts_map.get(inc.id, {})
        response.append(
            IncidentListResponse(
                id=inc.id,
                title=inc.title,
                severity=inc.severity,
                status=inc.status,
                created_at=inc.created_at,
                resolved_at=inc.resolved_at,
                log_count=counts.get("log_count", 0),
                commit_count=counts.get("commit_count", 0),
                alert_count=counts.get("alert_count", 0),
            )
        )
    return response


@router.get("/metrics/accuracy")
async def get_accuracy_metrics(
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return real feedback and resolution metrics computed from stored records."""
    resolved_count = await db.scalar(
        select(func.count()).where(Incident.status == IncidentStatus.RESOLVED)
    ) or 0
    total_incidents = await db.scalar(select(func.count()).select_from(Incident)) or 0
    confirmed = await db.scalar(
        select(func.count()).where(RootCauseHypothesis.feedback_status == "confirmed")
    ) or 0
    incorrect = await db.scalar(
        select(func.count()).where(RootCauseHypothesis.feedback_status == "incorrect")
    ) or 0
    false_pos = await db.scalar(
        select(func.count()).where(RootCauseHypothesis.feedback_status == "false_positive")
    ) or 0
    reviewed = confirmed + incorrect + false_pos
    return {
        "total_incidents": total_incidents,
        "resolved_incidents": resolved_count,
        "feedback_confirmed": confirmed,
        "feedback_incorrect": incorrect,
        "feedback_false_positive": false_pos,
        "feedback_total": reviewed,
        "confirmation_rate": round(confirmed / reviewed, 3) if reviewed > 0 else None,
    }


@router.get("/{incident_id}", response_model=IncidentResponse)
async def get_incident(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> IncidentResponse:
    incident = await _get_or_404(db, incident_id)
    return _to_response(incident, await _get_counts(db, incident_id))


@router.patch("/{incident_id}", response_model=IncidentResponse)
async def update_incident(
    incident_id: str,
    payload: IncidentUpdate,
    db: AsyncSession = Depends(get_db),
) -> IncidentResponse:
    incident = await _get_or_404(db, incident_id)
    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(incident, key, value)
    await db.flush()
    await db.refresh(incident)
    return _to_response(incident, await _get_counts(db, incident_id))


@router.post("/{incident_id}/resolve", response_model=IncidentResponse)
async def resolve_incident(
    incident_id: str,
    payload: IncidentResolve,
    db: AsyncSession = Depends(get_db),
) -> IncidentResponse:
    incident = await _get_or_404(db, incident_id)
    incident.status = IncidentStatus.RESOLVED
    incident.resolved_at = datetime.now(timezone.utc)
    incident.fix_applied = payload.fix_applied
    incident.affected_services = json.dumps(payload.affected_services)
    await db.flush()
    await db.refresh(incident)
    return _to_response(incident, await _get_counts(db, incident_id))


@router.get("/{incident_id}/postmortem/export")
async def export_postmortem(
    incident_id: str,
    format: str = Query("markdown", pattern=r"^(markdown|json)$"),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export incident summary, postmortem, and ranked hypotheses as Markdown or JSON."""
    incident = await _get_or_404(db, incident_id)
    hyps_res = await db.execute(
        select(RootCauseHypothesis)
        .where(RootCauseHypothesis.incident_id == incident_id)
        .order_by(RootCauseHypothesis.rank)
    )
    hyps = list(hyps_res.scalars().all())
    pm = {}
    if incident.postmortem_summary:
        try:
            pm = json.loads(incident.postmortem_summary)
        except json.JSONDecodeError:
            pm = {"summary": incident.postmortem_summary}

    severity_val = (
        incident.severity.value
        if hasattr(incident.severity, "value")
        else str(incident.severity)
    )
    status_val = (
        incident.status.value
        if hasattr(incident.status, "value")
        else str(incident.status)
    )

    if format == "json":
        payload = {
            "id": incident.id,
            "title": incident.title,
            "severity": severity_val,
            "status": status_val,
            "created_at": incident.created_at.isoformat(),
            "resolved_at": incident.resolved_at.isoformat() if incident.resolved_at else None,
            "fix_applied": incident.fix_applied,
            "postmortem": pm,
            "hypotheses": [
                {
                    "rank": h.rank,
                    "title": h.title,
                    "confidence_score": h.confidence_score,
                    "confidence_source": h.confidence_source,
                    "suggested_fix": h.suggested_fix,
                    "feedback_status": h.feedback_status,
                }
                for h in hyps
            ],
        }
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="postmortem-{incident.id[:8]}.json"'},
        )

    lines = [
        f"# Incident Postmortem: {incident.title}",
        "",
        f"- **Severity:** {severity_val}",
        f"- **Status:** {status_val}",
        f"- **Created:** {incident.created_at.isoformat()}",
        f"- **Resolved:** {incident.resolved_at.isoformat() if incident.resolved_at else 'Open'}",
        f"- **Fix Applied:** {incident.fix_applied or 'N/A'}",
        "",
    ]
    if pm:
        lines.extend([
            "## Postmortem Summary",
            pm.get("summary", ""),
            "",
            f"- **Root Cause:** {pm.get('root_cause', 'N/A')}",
            f"- **Detection:** {pm.get('detection_method', 'N/A')}",
            f"- **Resolution:** {pm.get('resolution', 'N/A')}",
        ])
        if pm.get("lessons_learned"):
            lines.append("- **Lessons Learned:**")
            for lesson in pm["lessons_learned"]:
                lines.append(f"  - {lesson}")
        lines.append("")

    if hyps:
        lines.append("## Root Cause Hypotheses")
        for h in hyps:
            fb = f" [{h.feedback_status}]" if h.feedback_status else ""
            lines.append(
                f"{h.rank}. **{h.title}** ({h.confidence_score:.0%}, `{h.confidence_source}`){fb}"
            )
            if h.suggested_fix:
                lines.append(f"   - Fix: {h.suggested_fix}")
            if h.auto_fix_snippet:
                lines.append(f"   - Snippet: `{h.auto_fix_snippet}`")
        lines.append("")

    return Response(
        content="\n".join(lines),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="postmortem-{incident.id[:8]}.md"'},
    )


@router.delete("/{incident_id}")
async def delete_incident(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> Response:
    incident = await _get_or_404(db, incident_id)
    await db.delete(incident)
    await db.flush()
    try:
        from services.vector_store import get_vector_store
        await get_vector_store().delete_by_incident(incident_id)
    except Exception:
        pass
    return Response(status_code=204)


# ── Helpers ──────────────────────────────────────────────────────────────


async def _get_or_404(db: AsyncSession, incident_id: str) -> Incident:
    result = await db.execute(
        select(Incident).where(Incident.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(404, f"Incident {incident_id} not found")
    return incident


async def _get_counts(db: AsyncSession, incident_id: str) -> dict:
    bulk = await _get_bulk_counts(db, [incident_id])
    return bulk.get(
        incident_id,
        {"log_count": 0, "commit_count": 0, "alert_count": 0, "hypothesis_count": 0},
    )


async def _get_bulk_counts(db: AsyncSession, incident_ids: list[str]) -> dict[str, dict]:
    counts: dict[str, dict] = {
        iid: {"log_count": 0, "commit_count": 0, "alert_count": 0, "hypothesis_count": 0}
        for iid in incident_ids
    }
    if not incident_ids:
        return counts

    queries = [
        ("log_count", LogEntry, LogEntry.incident_id),
        ("commit_count", GitCommit, GitCommit.incident_id),
        ("alert_count", MonitoringAlert, MonitoringAlert.incident_id),
        ("hypothesis_count", RootCauseHypothesis, RootCauseHypothesis.incident_id),
    ]
    for field, model, col in queries:
        rows = await db.execute(
            select(col, func.count()).where(col.in_(incident_ids)).group_by(col)
        )
        for iid, cnt in rows.all():
            if iid in counts:
                counts[iid][field] = cnt

    return counts


def _to_response(
    incident: Incident, counts: dict | None = None
) -> IncidentResponse:
    data = {
        "id": incident.id,
        "title": incident.title,
        "description": incident.description,
        "severity": incident.severity,
        "status": incident.status,
        "created_at": incident.created_at,
        "resolved_at": incident.resolved_at,
        "postmortem_summary": incident.postmortem_summary,
        "affected_services": incident.affected_services,
        "fix_applied": incident.fix_applied,
        "group_key": incident.group_key,
        "repo_name": incident.repo_name,
    }
    if counts:
        data.update(counts)
    return IncidentResponse(**data)
