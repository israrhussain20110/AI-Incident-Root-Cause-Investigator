"""
ReAct Tools available for the RCA Agent.
These tools allow the LLM to inspect commits, logs, alerts, and correlations dynamically.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.alert import MonitoringAlert
from models.git_commit import GitCommit
from models.log_entry import LogEntry
from schemas.hypothesis import TimelineEvent
from services.correlation_engine import CorrelationEngine


async def query_commits(db: AsyncSession, incident_id: str, query: str = "") -> str:
    """Fetch relevant commits (including changed files and diff summaries) for the incident."""
    stmt = (
        select(GitCommit)
        .where(GitCommit.incident_id == incident_id)
        .order_by(GitCommit.timestamp.desc())
    )
    commits = (await db.execute(stmt)).scalars().all()

    q = query.lower().strip()
    res = []
    for c in commits:
        searchable = f"{c.sha} {c.author} {c.message} {c.files_changed or ''} {c.diff_summary or ''}".lower()
        if not q or q in searchable:
            entry = f"[{c.sha[:8]}] {c.author} @ {c.timestamp.isoformat()}: {c.message}"
            if c.files_changed:
                entry += f"\n  Files: {c.files_changed}"
            if c.diff_summary:
                entry += f"\n  Diff: {c.diff_summary[:300]}"
            res.append(entry)
    return "\n".join(res) if res else "No matching commits found."


async def get_correlation_scores(
    db: AsyncSession, incident_id: str, timeline: list[TimelineEvent]
) -> str:
    """Fetch the deterministic correlation scores and signal breakdowns."""
    engine = CorrelationEngine()
    candidates = await engine.correlate(db, incident_id, timeline)

    lines = []
    for c in candidates[:5]:
        breakdown = ", ".join(f"{k}={v}" for k, v in c.score_breakdown.items())
        lines.append(
            f"- [{c.source_type}] {c.title}: Score {c.total_score:.1f} ({breakdown})"
        )
    return "\n".join(lines) if lines else "No correlations found."


async def query_logs(
    db: AsyncSession, incident_id: str, level: str = "ERROR", keyword: str = ""
) -> str:
    """Fetch log summary for the incident filtered by level and optional keyword."""
    stmt = (
        select(LogEntry)
        .where(LogEntry.incident_id == incident_id)
        .order_by(LogEntry.timestamp.asc().nullslast())
    )
    if level:
        stmt = stmt.where(LogEntry.level == level.upper())

    logs = (await db.execute(stmt)).scalars().all()
    kw = keyword.lower().strip()

    res = []
    for log in logs:
        msg = log.parsed_message or log.raw_text
        if kw and kw not in msg.lower() and kw not in (log.source or "").lower():
            continue
        ts = log.timestamp.strftime("%H:%M:%S") if log.timestamp else "-"
        res.append(f"[{ts}] {log.level or 'LOG'} [{log.source or '-'}] {msg}")
        if len(res) >= 25:
            break
    return "\n".join(res) if res else "No matching logs found."


async def query_alerts(db: AsyncSession, incident_id: str) -> str:
    """Fetch monitoring alerts and metric values for the incident."""
    stmt = (
        select(MonitoringAlert)
        .where(MonitoringAlert.incident_id == incident_id)
        .order_by(MonitoringAlert.timestamp.asc())
    )
    alerts = (await db.execute(stmt)).scalars().all()

    res = []
    for a in alerts:
        ts = a.timestamp.strftime("%H:%M:%S") if a.timestamp else "-"
        metric = (
            f" ({a.metric_name}={a.metric_value})"
            if a.metric_name is not None
            else ""
        )
        res.append(
            f"[{ts}] [{a.severity.upper()}] {a.alert_name} ({a.source}){metric}: {a.description or ''}"
        )
    return "\n".join(res) if res else "No alerts found."


class ToolRegistry:
    def __init__(self, db: AsyncSession, incident_id: str, timeline: list[TimelineEvent]):
        self.db = db
        self.incident_id = incident_id
        self.timeline = timeline
        self.tools = {
            "query_commits": self._query_commits,
            "get_correlation_scores": self._get_correlation_scores,
            "query_logs": self._query_logs,
            "query_alerts": self._query_alerts,
        }

    def get_tool_descriptions(self) -> str:
        return (
            "Available tools:\n"
            "- query_commits(query: str = ''): Search commits by keyword, SHA, or file path (returns files & diffs).\n"
            "- get_correlation_scores(): Get the top deterministic root cause candidates with signal breakdowns.\n"
            "- query_logs(level: str = 'ERROR', keyword: str = ''): Fetch logs matching severity level and optional keyword.\n"
            "- query_alerts(): Inspect all monitoring alerts and metric values for this incident.\n"
        )

    async def execute(self, tool_name: str, **kwargs) -> str:
        if tool_name not in self.tools:
            return f"Error: Tool {tool_name} not found."
        try:
            return await self.tools[tool_name](**kwargs)
        except Exception as e:
            return f"Error executing {tool_name}: {str(e)}"

    async def _query_commits(self, query: str = "") -> str:
        return await query_commits(self.db, self.incident_id, query)

    async def _get_correlation_scores(self) -> str:
        return await get_correlation_scores(self.db, self.incident_id, self.timeline)

    async def _query_logs(self, level: str = "ERROR", keyword: str = "") -> str:
        return await query_logs(self.db, self.incident_id, level, keyword)

    async def _query_alerts(self) -> str:
        return await query_alerts(self.db, self.incident_id)
