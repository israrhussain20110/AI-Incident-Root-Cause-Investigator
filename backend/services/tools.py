"""
ReAct Tools available for the RCA Agent.
These tools allow the LLM to inspect commits, logs, and correlations dynamically.
"""

from typing import Any
import json
from sqlalchemy.ext.asyncio import AsyncSession
from models.git_commit import GitCommit
from services.correlation_engine import CorrelationEngine
from schemas.hypothesis import TimelineEvent

async def query_commits(db: AsyncSession, incident_id: str, query: str = "") -> str:
    """Fetch relevant commits for the incident."""
    from sqlalchemy import select
    stmt = select(GitCommit).where(GitCommit.incident_id == incident_id)
    commits = (await db.execute(stmt)).scalars().all()
    
    res = []
    for c in commits:
        if query.lower() in c.message.lower() or query.lower() in c.sha.lower():
            res.append(f"[{c.sha[:7]}] {c.author}: {c.message}")
    return "\n".join(res) if res else "No commits found."

async def get_correlation_scores(
    db: AsyncSession, incident_id: str, timeline: list[TimelineEvent]
) -> str:
    """Fetch the deterministic correlation scores."""
    engine = CorrelationEngine()
    candidates = await engine.correlate(db, incident_id, timeline)
    
    lines = []
    for c in candidates[:5]:
        lines.append(f"- {c.source_type} {c.title}: Score {c.total_score:.1f}")
    return "\n".join(lines) if lines else "No correlations found."

async def query_logs(db: AsyncSession, incident_id: str, level: str = "ERROR") -> str:
    """Fetch log summary for the incident."""
    from models.log_entry import LogEntry
    from sqlalchemy import select
    
    stmt = select(LogEntry).where(
        LogEntry.incident_id == incident_id,
        LogEntry.level == level
    ).limit(20)
    logs = (await db.execute(stmt)).scalars().all()
    
    res = []
    for log in logs:
        ts = log.timestamp.strftime("%H:%M:%S") if log.timestamp else ""
        res.append(f"[{ts}] {log.level} {log.source}: {log.parsed_message or log.raw_text}")
    return "\n".join(res) if res else "No logs found."

class ToolRegistry:
    def __init__(self, db: AsyncSession, incident_id: str, timeline: list[TimelineEvent]):
        self.db = db
        self.incident_id = incident_id
        self.timeline = timeline
        self.tools = {
            "query_commits": self._query_commits,
            "get_correlation_scores": self._get_correlation_scores,
            "query_logs": self._query_logs,
        }

    def get_tool_descriptions(self) -> str:
        return (
            "Available tools:\n"
            "- query_commits(query: str): Search for commits by keyword or SHA.\n"
            "- get_correlation_scores(): Get the top deterministic root cause candidates.\n"
            "- query_logs(level: str): Fetch the latest logs matching a severity level (e.g., ERROR).\n"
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

    async def _query_logs(self, level: str = "ERROR") -> str:
        return await query_logs(self.db, self.incident_id, level)
