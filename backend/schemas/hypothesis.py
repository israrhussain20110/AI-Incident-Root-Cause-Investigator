"""Root cause hypothesis response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, computed_field


def classify_snippet_risk(snippet: Optional[str]) -> str:
    """Classify an auto-fix CLI/code snippet into a safety tier."""
    if not snippet or not snippet.strip():
        return "none"
    low = snippet.lower()
    destructive_tokens = (
        "rm -rf", "drop table", "drop database", "truncate ", "delete from",
        "kubectl delete", "terraform destroy", "git reset --hard", "force-push",
        "--force", "pkill -9", "kill -9",
    )
    if any(tok in low for tok in destructive_tokens):
        return "destructive"
    rollback_tokens = ("git revert", "rollout undo", "helm rollback", "rollback")
    if any(tok in low for tok in rollback_tokens):
        return "rollback"
    readonly_prefixes = ("SELECT ", "cat ", "grep ", "kubectl get", "kubectl logs", "kubectl describe", "curl -s", "tail ", "ps ", "df ", "free ")
    stripped = snippet.strip()
    if any(stripped.startswith(p) for p in readonly_prefixes):
        return "read-only"
    return "modify"


class HypothesisFeedbackRequest(BaseModel):
    status: Literal["confirmed", "incorrect", "false_positive"]
    note: Optional[str] = Field(default=None, max_length=1000)


class HypothesisResponse(BaseModel):
    id: str
    incident_id: str
    rank: int
    title: str
    description: str
    confidence_score: float
    deterministic_score: float
    llm_enhanced: bool
    confidence_source: str
    supporting_evidence: Optional[str] = None
    evidence_breakdown: Optional[str] = None
    why_not_reason: Optional[str] = None
    suggested_fix: Optional[str] = None
    auto_fix_snippet: Optional[str] = None
    feedback_status: Optional[str] = None
    feedback_note: Optional[str] = None
    feedback_at: Optional[datetime] = None
    created_at: datetime

    @computed_field
    @property
    def risk_level(self) -> str:
        return classify_snippet_risk(self.auto_fix_snippet)

    model_config = {"from_attributes": True}


class AnalysisResponse(BaseModel):
    task_id: str
    status: str  # queued, processing, completed, failed
    incident_id: str
    message: str


class AnalysisStatusResponse(BaseModel):
    task_id: str
    status: str
    incident_id: str
    progress: Optional[str] = None
    hypotheses_count: int = 0
    tokens_used: int = 0
    cost_estimate: float = 0.0
    degraded: bool = False
    error: Optional[str] = None


class TimelineEvent(BaseModel):
    """Unified timeline event merging logs, commits, and alerts."""
    id: str
    event_type: str  # log_cluster | commit | alert | log_entry
    timestamp: datetime
    title: str
    description: str
    severity: Optional[str] = None
    source: Optional[str] = None
    metadata: Optional[dict] = None
    correlation_id: Optional[str] = None
