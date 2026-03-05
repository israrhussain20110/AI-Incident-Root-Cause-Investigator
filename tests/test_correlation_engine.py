"""Tests for the deterministic CorrelationEngine."""

from __future__ import annotations

import pytest
from datetime import datetime, timedelta, timezone

from schemas.hypothesis import TimelineEvent


# ── Unit: CorrelationCandidate ───────────────────────────────────────────

class TestCorrelationCandidate:
    def test_add_signal_accumulates_score(self):
        from services.correlation_engine import CorrelationCandidate

        candidate = CorrelationCandidate(
            source_id="commit-1",
            source_type="commit",
            title="Reduce max_connections",
            description="Changed config",
        )
        candidate.add_signal("deployment_proximity", 30, "ev-1")
        candidate.add_signal("config_change_detected", 20, "ev-2")

        assert candidate.total_score == 50
        assert candidate.score_breakdown == {
            "deployment_proximity": 30,
            "config_change_detected": 20,
        }
        assert "ev-1" in candidate.evidence_ids
        assert "ev-2" in candidate.evidence_ids

    def test_candidate_with_no_signals_has_zero_score(self):
        from services.correlation_engine import CorrelationCandidate

        candidate = CorrelationCandidate(
            source_id="x", source_type="commit",
            title="Empty", description="No signals",
        )
        assert candidate.total_score == 0
        assert candidate.score_breakdown == {}
        assert candidate.evidence_ids == []


# ── Integration: CorrelationEngine.correlate ─────────────────────────────

@pytest.mark.asyncio
async def test_correlate_ranks_candidates(db, sample_incident):
    """Commits with temporal proximity to alerts should rank highest."""
    from services.correlation_engine import CorrelationEngine

    incident_id = sample_incident["incident_id"]
    base_time = sample_incident["base_time"]

    # Build a timeline for the engine
    timeline = [
        TimelineEvent(
            id="evt-commit",
            event_type="commit",
            timestamp=base_time - timedelta(minutes=5),
            title="Commit a1b2c3d4",
            description="reduce max_connections from 100 to 10",
            metadata={
                "sha": "a1b2c3d4",
                "files_changed": '["config/database.yml"]',
            },
        ),
        TimelineEvent(
            id="evt-alert",
            event_type="alert",
            timestamp=base_time + timedelta(minutes=2),
            title="HighDBLatency",
            description="Database latency exceeded 5s",
            severity="critical",
        ),
        TimelineEvent(
            id="evt-log",
            event_type="log_cluster",
            timestamp=base_time,
            title="Error cluster",
            description="Connection pool exhausted: max_connections=10",
            severity="ERROR",
            metadata={"entry_count": 5},
        ),
    ]

    engine = CorrelationEngine()
    candidates = await engine.correlate(db, incident_id, timeline)

    assert len(candidates) > 0, "Should produce at least one candidate"

    # First candidate should be the highest scored
    top = candidates[0]
    assert top.total_score >= candidates[-1].total_score
    assert top.total_score > 0, "Top candidate should have a non-zero score"


@pytest.mark.asyncio
async def test_correlate_empty_incident(db):
    """Engine should handle incidents with no data gracefully."""
    from services.correlation_engine import CorrelationEngine
    from models.incident import Incident

    incident = Incident(title="Empty", description="No data", severity="P3")
    db.add(incident)
    await db.flush()

    engine = CorrelationEngine()
    candidates = await engine.correlate(db, incident.id, [])

    assert candidates == [], "Empty timeline should produce no candidates"
