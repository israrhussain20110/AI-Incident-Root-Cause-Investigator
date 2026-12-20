"""
Incident Summarizer — generates structured postmortems on resolution
and stores them in the vector DB for the incident memory learning loop.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import structlog
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models.incident import Incident
from models.log_entry import LogEntry
from models.git_commit import GitCommit
from models.alert import MonitoringAlert
from models.hypothesis import RootCauseHypothesis
from services.embedding_service import EmbeddingService
from services.llm_client import LLMClient
from services.sanitizer import wrap_untrusted
from services.vector_store import VectorStoreInterface

logger = structlog.get_logger()

POSTMORTEM_PROMPT = """You are writing a concise, structured incident postmortem.

Given the incident details, timeline, and root cause analysis, produce a JSON response:
{
  "summary": "1-2 sentence summary of what happened",
  "root_cause": "What caused the incident",
  "affected_services": ["service1", "service2"],
  "detection_method": "How was it detected",
  "resolution": "How was it resolved",
  "lessons_learned": ["lesson1", "lesson2"],
  "tags": ["redis", "memory-leak", "deployment"]
}

Be concise and factual. Focus on what would help prevent similar incidents."""


class IncidentSummarizer:
    """
    On incident resolution:
    1. Generate structured postmortem
    2. Embed and store in vector DB
    3. Tag with infrastructure components
    """

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStoreInterface,
    ) -> None:
        self.embedding_svc = embedding_service
        self.vector_store = vector_store
        self.llm = LLMClient()

    async def summarize_and_store(
        self, db: AsyncSession, incident_id: str
    ) -> dict:
        """Generate postmortem, embed, and store in vector DB."""

        result = await db.execute(
            select(Incident).where(Incident.id == incident_id)
        )
        incident = result.scalar_one()

        # Build context
        context = await self._build_context(db, incident)

        # Try LLM summarization
        postmortem = await self._generate_postmortem(incident, context)

        # Update incident with postmortem
        incident.postmortem_summary = json.dumps(postmortem)

        # Embed and store in vector DB for future retrieval
        summary_text = (
            f"Incident: {incident.title}. "
            f"Root Cause: {postmortem.get('root_cause', 'Unknown')}. "
            f"Resolution: {postmortem.get('resolution', incident.fix_applied or 'Unknown')}. "
            f"Services: {', '.join(postmortem.get('affected_services', []))}."
        )

        severity_val = (
            incident.severity.value
            if hasattr(incident.severity, "value")
            else str(incident.severity)
        )

        embedding = await self.embedding_svc.embed_single_async(summary_text)
        if embedding:
            await self.vector_store.add_documents(
                collection="past_incidents",
                ids=[incident_id],
                documents=[summary_text],
                embeddings=[embedding],
                metadatas=[{
                    "incident_id": incident_id,
                    "type": "past_incident",
                    "severity": severity_val,
                    "title": incident.title,
                    "tags": json.dumps(postmortem.get("tags", [])),
                    "resolved_at": (incident.resolved_at or datetime.now(timezone.utc)).isoformat(),
                }],
            )

        await db.flush()
        logger.info(
            "incident_postmortem_stored",
            incident_id=incident_id,
            tags=postmortem.get("tags", []),
        )
        return postmortem

    async def _generate_postmortem(
        self, incident: Incident, context: str
    ) -> dict:
        """Generate postmortem via LLM or fallback to template."""
        severity_val = (
            incident.severity.value
            if hasattr(incident.severity, "value")
            else str(incident.severity)
        )

        user_prompt = wrap_untrusted(
            "incident_postmortem_data",
            (
                f"Incident Title: {incident.title}\n"
                f"Severity: {severity_val}\n"
                f"Description: {incident.description}\n"
                f"Fix Applied: {incident.fix_applied or 'Not specified'}\n\n"
                f"Context:\n{context}"
            ),
        )

        result = await self.llm.complete_json(
            messages=[
                {"role": "system", "content": POSTMORTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            model_override=settings.effective_llm_fast_model,
        )

        if result:
            return result

        # Fallback: template-based postmortem
        return {
            "summary": f"Incident '{incident.title}' ({severity_val})",
            "root_cause": incident.fix_applied or "See hypotheses for details",
            "affected_services": json.loads(incident.affected_services)
            if incident.affected_services
            else [],
            "detection_method": "Manual / monitoring alert",
            "resolution": incident.fix_applied or "Unknown",
            "lessons_learned": [],
            "tags": [],
        }

    async def _build_context(self, db: AsyncSession, incident: Incident) -> str:
        """Build context from incident data for the postmortem prompt."""
        parts = []

        # Top hypothesis
        hyp_result = await db.execute(
            select(RootCauseHypothesis)
            .where(RootCauseHypothesis.incident_id == incident.id)
            .order_by(RootCauseHypothesis.rank)
            .limit(3)
        )
        hypotheses = hyp_result.scalars().all()
        if hypotheses:
            parts.append("Top Hypotheses:")
            for h in hypotheses:
                parts.append(
                    f"  #{h.rank} [{h.confidence_source}] {h.title} "
                    f"(confidence: {h.confidence_score:.0%})"
                )

        # Log summary
        log_count = await db.scalar(
            select(func.count()).where(LogEntry.incident_id == incident.id)
        )
        error_count = await db.scalar(
            select(func.count()).where(
                LogEntry.incident_id == incident.id,
                LogEntry.level.in_(["ERROR", "FATAL", "CRITICAL"]),
            )
        )
        parts.append(f"\nLogs: {log_count} total, {error_count} errors")

        # Commits
        commit_result = await db.execute(
            select(GitCommit).where(GitCommit.incident_id == incident.id).limit(5)
        )
        commits = commit_result.scalars().all()
        if commits:
            parts.append("\nRecent Commits:")
            for c in commits:
                parts.append(f"  {c.sha[:8]} by {c.author}: {c.message[:100]}")

        return "\n".join(parts)
