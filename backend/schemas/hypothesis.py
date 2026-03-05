"""Root cause hypothesis response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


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
    created_at: datetime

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
    event_type: str  # log_cluster | commit | alert
    timestamp: datetime
    title: str
    description: str
    severity: Optional[str] = None
    source: Optional[str] = None
    metadata: Optional[dict] = None
    correlation_id: Optional[str] = None
