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

RULES:
1. Rank hypotheses by likelihood (1 = most likely)
2. Confidence scores must be calibrated: >0.8 only if strong multi-signal evidence
3. Every evidence claim must reference actual data from the input
4. For hypotheses ranked 2+, include "why_not_reason" explaining why it ranked lower
5. Suggested fixes must be actionable and specific
6. Include an "auto_fix_snippet" containing exact code, CLI commands, or scripts if applicable
7. Maximum 5 hypotheses

{tool_descriptions}

To use a tool, reply ONLY with a JSON object in this format:
{{"action": "tool_name", "kwargs": {{"param": "value"}}}}
Do not include any other text when calling a tool.

To provide the final answer (hypotheses), reply ONLY with a JSON object in this format:
{{
  "hypotheses": [
    {{
      "rank": 1,
      "title": "Brief root cause title",
      "description": "Detailed explanation of the root cause",
      "confidence_score": 0.85,
      "supporting_evidence": ["Evidence item 1", "Evidence item 2"],
      "evidence_breakdown": {{"deployment_proximity": "Commit abc123 deployed..."}},
      "why_not_reason": null,
      "suggested_fix": "Rollback commit abc123",
      "auto_fix_snippet": "git revert abc123"
    }}
  ]
}}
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
        self.db = None
        self.stream_callback = None
        self.last_degraded: bool = False

    async def generate_hypotheses(
        self,
        db: AsyncSession,
        incident_id: str,
        timeline: list[TimelineEvent],
        candidates: list[CorrelationCandidate],
        stream_callback=None,
    ) -> list[RootCauseHypothesis]:
        """
        Generate ranked root cause hypotheses.
        Always produces results — degrades gracefully without LLM.
        """
        self.db = db
        self.stream_callback = stream_callback
        self.last_degraded = False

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
        self.last_degraded = True
        logger.info("llm_degraded_to_deterministic", incident_id=incident_id)
        if self.stream_callback:
            await self.stream_callback({
                "type": "status",
                "message": "LLM unavailable or budget reached — using deterministic hypotheses.",
            })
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

        from services.tools import ToolRegistry
        tools = ToolRegistry(self.db, incident_id, timeline)
        sys_prompt = SYSTEM_PROMPT.format(tool_descriptions=tools.get_tool_descriptions())

        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ]
        
        # Stream the reasoning callback if attached
        if hasattr(self, "stream_callback") and self.stream_callback:
            await self.stream_callback({"type": "status", "message": "Initiated ReAct reasoning loop..."})

        # ReAct Loop
        max_iterations = 5
        response_data = None

        for i in range(max_iterations):
            if self.budget.remaining <= 0 and i > 0:
                logger.warning("react_token_budget_exhausted", iteration=i)
                break

            response = await self.llm.complete_json(
                messages, temperature=0.2, token_budget=self.budget
            )

            if not response:
                return None

            if "action" in response:
                action = response["action"]
                kwargs = response.get("kwargs", {})

                if hasattr(self, "stream_callback") and self.stream_callback:
                    await self.stream_callback({
                        "type": "tool_call",
                        "tool": action,
                        "kwargs": kwargs,
                    })

                obs = await tools.execute(action, **kwargs)

                if hasattr(self, "stream_callback") and self.stream_callback:
                    await self.stream_callback({
                        "type": "observation",
                        "result": obs[:200] + "..." if len(obs) > 200 else obs,
                    })

                messages.append({"role": "assistant", "content": json.dumps(response)})
                messages.append({"role": "user", "content": f"Observation: {obs}"})

            elif "hypotheses" in response:
                response_data = response
                if hasattr(self, "stream_callback") and self.stream_callback:
                    await self.stream_callback({"type": "status", "message": "Generated final hypotheses."})
                break
            else:
                messages.append({"role": "assistant", "content": json.dumps(response)})
                messages.append({"role": "user", "content": "Format error: MUST return purely 'action' JSON or 'hypotheses' JSON. Do not return anything else."})

        if not response_data or "hypotheses" not in response_data:
            return None

        # Parse into ORM objects
        hypotheses: list[RootCauseHypothesis] = []
        for h_data in response_data["hypotheses"][:5]:
            det_score = self._match_deterministic_score(h_data, candidates)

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
                auto_fix_snippet=h_data.get("auto_fix_snippet"),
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
        severity_val = (
            incident.severity.value
            if hasattr(incident.severity, "value")
            else str(incident.severity)
        )
        return (
            f"Incident: {incident.title}\n"
            f"Severity: {severity_val}\n"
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

    @staticmethod
    def _match_deterministic_score(
        h_data: dict, candidates: list[CorrelationCandidate]
    ) -> float:
        """Match an AI hypothesis back to its closest deterministic candidate score."""
        if not candidates:
            return 0.0
        haystack = " ".join([
            str(h_data.get("title", "")),
            str(h_data.get("description", "")),
            json.dumps(h_data.get("supporting_evidence", [])),
        ]).lower()

        best_score = 0.0
        best_overlap = 0
        for c in candidates:
            if c.title.lower() in haystack:
                return c.total_score
            tokens = [t for t in c.title.lower().replace(":", " ").split() if len(t) >= 4]
            overlap = sum(1 for t in tokens if t in haystack)
            if overlap > best_overlap:
                best_overlap = overlap
                best_score = c.total_score
        return best_score if best_overlap >= 1 else 0.0
