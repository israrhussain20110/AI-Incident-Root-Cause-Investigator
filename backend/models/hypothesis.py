"""RootCauseHypothesis ORM model — ranked hypothesis produced by the RCA engine."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import String, Text, DateTime, Float, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base, generate_uuid


class RootCauseHypothesis(Base):
    __tablename__ = "root_cause_hypotheses"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    incident_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )

    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)

    # Deterministic vs. LLM contribution breakdown
    deterministic_score: Mapped[float] = mapped_column(Float, default=0.0)
    llm_enhanced: Mapped[bool] = mapped_column(default=False)

    # Evidence and explainability (stored as JSON strings)
    supporting_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_breakdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    why_not_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Actionable output
    suggested_fix: Mapped[str | None] = mapped_column(Text, nullable=True)
    auto_fix_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Human-in-the-loop feedback
    feedback_status: Mapped[str | None] = mapped_column(
        String(30), nullable=True  # confirmed | incorrect | false_positive
    )
    feedback_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Confidence source
    confidence_source: Mapped[str] = mapped_column(
        String(20), default="rule-based"  # "rule-based" | "ai-enhanced"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    incident: Mapped["Incident"] = relationship(back_populates="hypotheses")  # noqa: F821
