"""
Temporal Event Chain Builder — merges logs, commits, and alerts into a
unified chronological timeline and detects cascade failure patterns.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.log_entry import LogEntry
from models.git_commit import GitCommit
from models.alert import MonitoringAlert
from schemas.hypothesis import TimelineEvent

logger = structlog.get_logger()


class TimelineBuilder:
    """Builds a merged, chronological timeline from all data sources."""

    async def build_timeline(
        self, db: AsyncSession, incident_id: str
    ) -> list[TimelineEvent]:
        """Merge logs, commits, and alerts into a single ordered timeline."""

        events: list[TimelineEvent] = []

        # ── Log clusters (deduplicated by cluster_id) ────────────────────
        log_result = await db.execute(
            select(LogEntry)
            .where(LogEntry.incident_id == incident_id)
            .order_by(LogEntry.timestamp.asc().nullslast())
        )
        log_entries = log_result.scalars().all()

        # Group by cluster_id to reduce noise
        clusters: dict[str, list[LogEntry]] = {}
        unclustered: list[LogEntry] = []
        for entry in log_entries:
            if entry.cluster_id:
                clusters.setdefault(entry.cluster_id, []).append(entry)
            else:
                unclustered.append(entry)

        avg_cluster_size = (
            sum(len(entries) for entries in clusters.values()) / len(clusters)
            if clusters
            else 1.0
        )

        for cluster_id, entries in clusters.items():
            first = entries[0]
            levels = [e.level for e in entries if e.level]
            severity = max(
                levels,
                key=lambda l: {"FATAL": 5, "CRITICAL": 5, "ERROR": 4, "WARN": 3, "INFO": 2, "DEBUG": 1}.get(l, 0),
                default="INFO",
            ) if levels else "INFO"

            messages = list({e.parsed_message or e.raw_text for e in entries[:5]})
            summary = " | ".join(messages[:3])
            burst_factor = round(len(entries) / max(avg_cluster_size, 1.0), 2)

            events.append(TimelineEvent(
                id=cluster_id,
                event_type="log_cluster",
                timestamp=self._ensure_aware(first.timestamp or first.ingested_at),
                title=f"Log Cluster ({len(entries)} entries)",
                description=summary,
                severity=severity,
                source=first.source,
                metadata={
                    "entry_count": len(entries),
                    "burst_factor": burst_factor,
                    "levels": list(set(levels)),
                    "first_line": first.line_number,
                },
            ))

        for entry in unclustered:
            events.append(TimelineEvent(
                id=entry.id,
                event_type="log_entry",
                timestamp=self._ensure_aware(entry.timestamp or entry.ingested_at),
                title=entry.level or "LOG",
                description=entry.parsed_message or entry.raw_text,
                severity=entry.level,
                source=entry.source,
            ))

        # ── Git commits ──────────────────────────────────────────────────
        commit_result = await db.execute(
            select(GitCommit)
            .where(GitCommit.incident_id == incident_id)
            .order_by(GitCommit.timestamp.asc())
        )
        for commit in commit_result.scalars().all():
            events.append(TimelineEvent(
                id=commit.id,
                event_type="commit",
                timestamp=self._ensure_aware(commit.timestamp),
                title=f"Commit {commit.sha[:8]}",
                description=commit.message,
                source=commit.author,
                metadata={
                    "sha": commit.sha,
                    "author": commit.author,
                    "files_changed": commit.files_changed,
                    "diff_summary": commit.diff_summary,
                },
            ))

        # ── Monitoring alerts ────────────────────────────────────────────
        alert_result = await db.execute(
            select(MonitoringAlert)
            .where(MonitoringAlert.incident_id == incident_id)
            .order_by(MonitoringAlert.timestamp.asc())
        )
        for alert in alert_result.scalars().all():
            events.append(TimelineEvent(
                id=alert.id,
                event_type="alert",
                timestamp=self._ensure_aware(alert.timestamp),
                title=alert.alert_name,
                description=alert.description or f"Metric: {alert.metric_name} = {alert.metric_value}",
                severity=alert.severity,
                source=alert.source,
                metadata={
                    "metric_name": alert.metric_name,
                    "metric_value": alert.metric_value,
                },
            ))

        # Sort chronologically
        events.sort(key=lambda e: e.timestamp)

        # Detect correlations (cascade patterns)
        events = self._detect_cascades(events)

        logger.info(
            "timeline_built",
            incident_id=incident_id,
            total_events=len(events),
            log_clusters=len(clusters),
            commits=sum(1 for e in events if e.event_type == "commit"),
            alerts=sum(1 for e in events if e.event_type == "alert"),
        )
        return events

    def _detect_cascades(
        self, events: list[TimelineEvent], window_minutes: int = 10
    ) -> list[TimelineEvent]:
        """
        Mark cascade correlations:
        - Commit followed by error spike within window → correlation
        - Alert followed by error burst → correlation
        """
        if len(events) < 2:
            return events

        window = timedelta(minutes=window_minutes)

        for i, event in enumerate(events):
            if event.event_type == "commit":
                # Look ahead for error-level events within the window
                for j in range(i + 1, len(events)):
                    later = events[j]
                    if later.timestamp - event.timestamp > window:
                        break
                    if later.severity in ("ERROR", "FATAL", "CRITICAL", "critical"):
                        event.correlation_id = later.id
                        later.correlation_id = event.id
                        break

            elif event.event_type == "alert":
                # Look ahead for log clusters within the window
                for j in range(i + 1, len(events)):
                    later = events[j]
                    if later.timestamp - event.timestamp > window:
                        break
                    if later.event_type in ("log_cluster", "log_entry"):
                        event.correlation_id = later.id
                        later.correlation_id = event.id
                        break

        return events

    @staticmethod
    def _ensure_aware(dt: datetime) -> datetime:
        """Normalize naive datetimes (e.g. from SQLite) to UTC-aware."""
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt
