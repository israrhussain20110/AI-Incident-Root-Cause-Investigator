"""
Root Cause Hypothesis Agent — the hybrid brain.
Step 1: ALWAYS uses deterministic correlation scores.
Step 2: IF LLM available, enhances with RAG context and narrative explanation.
Step 3: IF LLM fails, returns deterministic-only results with degradation flag.
"""

from __future__ import annotations

import json
from typing import Optional

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.incident import Incident
from models.hypothesis import RootCauseHypothesis
from schemas.hypothesis import TimelineEvent
from services.correlation_engine import CorrelationCandidate
from services.llm_client import LLMClient
from services.rag_service import RAGService
from services.token_budget import TokenBudgetManager

logger = structlog.get_logger()

SYSTEM_PROMPT = """You are a senior Site Reliability Engineer (SRE) performing root cause analysis
on a production incident. You must be precise, evidence-based, and cite specific log entries,
commits, or alerts as supporting evidence.

Given:
- An incident description and timeline
- Deterministic correlation candidates with scores
- RAG-retrieved context (similar past incidents, related code changes, alerts)

Produce a JSON response with this schema:
{
  "hypotheses": [
    {
      "rank": 1,
      "title": "Brief root cause title",
      "description": "Detailed explanation of the root cause",
      "confidence_score": 0.85,
      "supporting_evidence": ["Evidence item 1", "Evidence item 2"],
      "evidence_breakdown": {
        "deployment_proximity": "Commit abc123 deployed 3 min before first error",
        "service_match": "Changed auth-service which matches error source",
        "log_pattern": "Repeated connection timeout errors"
      },
      "why_not_reason": null,
      "suggested_fix": "Rollback commit abc123 and check connection pool config"
    }
  ]
}

Rules:
- Rank hypotheses by likelihood (1 = most likely)
- Confidence scores must be calibrated: >0.8 only if strong multi-signal evidence
- Every evidence claim must reference actual data from the input
- For hypotheses ranked 2+, include "why_not_reason" explaining why it ranked lower
- Suggested fixes must be actionable and specific
- Maximum 5 hypotheses
"""


class RCAAgent:
    """
    Hybrid RCA engine:
    - Deterministic candidates always available
    - LLM enhancement optional (graceful degradation)
    """

    def __init__(
        self,
        rag_service: RAGService,
        budget: TokenBudgetManager,
    ) -> None:
        self.rag = rag_service
        self.budget = budget
        self.llm = LLMClient()

    async def generate_hypotheses(
        self,
        db: AsyncSession,
        incident_id: str,
        timeline: list[TimelineEvent],
        candidates: list[CorrelationCandidate],
    ) -> list[RootCauseHypothesis]:
        """
        Generate ranked root cause hypotheses.
        Always produces results — degrades gracefully without LLM.
        """

        # Get incident details
        result = await db.execute(
            select(Incident).where(Incident.id == incident_id)
        )
        incident = result.scalar_one()

        # Build incident summary for RAG
        incident_summary = self._build_incident_summary(incident, timeline)

        # Try LLM-enhanced analysis
        llm_hypotheses = await self._try_llm_analysis(
            incident, incident_id, incident_summary, timeline, candidates
        )

        if llm_hypotheses:
            return llm_hypotheses

        # Fallback: deterministic-only hypotheses
        logger.info("llm_degraded_to_deterministic", incident_id=incident_id)
        return self._build_deterministic_hypotheses(incident_id, candidates)

    async def _try_llm_analysis(
        self,
        incident: Incident,
        incident_id: str,
        incident_summary: str,
        timeline: list[TimelineEvent],
        candidates: list[CorrelationCandidate],
    ) -> Optional[list[RootCauseHypothesis]]:
        """Attempt LLM-enhanced analysis. Returns None on failure."""

        # Retrieve RAG context
        rag_context = await self.rag.retrieve_context(incident_summary, incident_id)
        rag_text = self.rag.format_context_for_prompt(rag_context)

        # Build the prompt within token budget
        timeline_text = self._format_timeline(timeline)
        candidates_text = self._format_candidates(candidates)

        user_prompt = self.budget.truncate_context([
            ("Incident", incident_summary, 10),
            ("Deterministic Candidates", candidates_text, 9),
            ("Timeline", timeline_text, 8),
            ("RAG Context", rag_text, 7),
        ])

        # Call LLM
        response = await self.llm.complete_json(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
        )

        if not response or "hypotheses" not in response:
            return None

        # Parse into ORM objects
        hypotheses: list[RootCauseHypothesis] = []
        for h_data in response["hypotheses"][:5]:
            # Find matching deterministic candidate
            det_score = 0.0
            for c in candidates:
                if c.title.lower() in h_data.get("title", "").lower():
                    det_score = c.total_score
                    break

            hypothesis = RootCauseHypothesis(
                incident_id=incident.id,
                rank=h_data.get("rank", len(hypotheses) + 1),
                title=h_data.get("title", "Unknown"),
                description=h_data.get("description", ""),
                confidence_score=min(h_data.get("confidence_score", 0.5), 1.0),
                deterministic_score=det_score,
                llm_enhanced=True,
                confidence_source="ai-enhanced",
                supporting_evidence=json.dumps(
                    h_data.get("supporting_evidence", [])
                ),
                evidence_breakdown=json.dumps(
                    h_data.get("evidence_breakdown", {})
                ),
                why_not_reason=h_data.get("why_not_reason"),
                suggested_fix=h_data.get("suggested_fix"),
            )
            hypotheses.append(hypothesis)

        return hypotheses if hypotheses else None

    def _build_deterministic_hypotheses(
        self,
        incident_id: str,
        candidates: list[CorrelationCandidate],
    ) -> list[RootCauseHypothesis]:
        """Build hypotheses from deterministic scores only."""
        hypotheses: list[RootCauseHypothesis] = []

        max_score = candidates[0].total_score if candidates else 1

        for i, candidate in enumerate(candidates[:5]):
            confidence = min(candidate.total_score / max(max_score * 1.2, 1), 0.95)

            hypothesis = RootCauseHypothesis(
                incident_id=incident_id,
                rank=i + 1,
                title=candidate.title,
                description=candidate.description,
                confidence_score=round(confidence, 2),
                deterministic_score=candidate.total_score,
                llm_enhanced=False,
                confidence_source="rule-based",
                supporting_evidence=json.dumps(candidate.evidence_ids),
                evidence_breakdown=json.dumps(candidate.score_breakdown),
                why_not_reason=(
                    f"Lower correlation score ({candidate.total_score:.0f}) "
                    f"compared to rank 1 ({max_score:.0f})"
                    if i > 0
                    else None
                ),
                suggested_fix=None,
            )
            hypotheses.append(hypothesis)

        if not hypotheses:
            hypotheses.append(RootCauseHypothesis(
                incident_id=incident_id,
                rank=1,
                title="Insufficient Data for Correlation",
                description=(
                    "No strong deterministic correlations found. "
                    "Consider adding more logs, commits, or alerts."
                ),
                confidence_score=0.1,
                deterministic_score=0.0,
                llm_enhanced=False,
                confidence_source="rule-based",
            ))

        return hypotheses

    # ── Prompt formatting helpers ────────────────────────────────────────

    def _build_incident_summary(
        self, incident: Incident, timeline: list[TimelineEvent]
    ) -> str:
        error_count = sum(
            1 for e in timeline
            if e.severity in ("ERROR", "FATAL", "CRITICAL")
        )
        return (
            f"Incident: {incident.title}\n"
            f"Severity: {incident.severity.value}\n"
            f"Description: {incident.description}\n"
            f"Timeline events: {len(timeline)}\n"
            f"Error-level events: {error_count}\n"
            f"Created: {incident.created_at.isoformat()}"
        )

    def _format_timeline(self, timeline: list[TimelineEvent]) -> str:
        lines = []
        for e in timeline[:30]:  # Limit timeline entries
            ts = e.timestamp.strftime("%H:%M:%S")
            lines.append(f"[{ts}] {e.event_type.upper()} | {e.severity or '-'} | {e.title}: {e.description[:150]}")
        return "\n".join(lines)

    def _format_candidates(self, candidates: list[CorrelationCandidate]) -> str:
        lines = []
        for c in candidates[:10]:
            breakdown = ", ".join(f"{k}={v}" for k, v in c.score_breakdown.items())
            lines.append(
                f"- [{c.source_type}] {c.title} "
                f"(total_score={c.total_score:.0f}, {breakdown})"
            )
        return "\n".join(lines) if lines else "No deterministic candidates found."
