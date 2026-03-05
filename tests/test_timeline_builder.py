"""Tests for the TimelineBuilder service."""

from __future__ import annotations

import pytest
from datetime import timedelta


@pytest.mark.asyncio
async def test_timeline_merges_all_sources(db, sample_incident):
    """Timeline should contain events from logs, commits, and alerts."""
    from services.timeline_builder import TimelineBuilder

    incident_id = sample_incident["incident_id"]
    builder = TimelineBuilder()
    timeline = await builder.build_timeline(db, incident_id)

    assert len(timeline) > 0, "Timeline should not be empty"

    event_types = {e.event_type for e in timeline}
    assert "commit" in event_types, "Timeline should contain commit events"
    assert "alert" in event_types, "Timeline should contain alert events"
    # Logs should appear as either log_entry or log_cluster
    assert event_types & {"log_entry", "log_cluster"}, "Timeline should contain log events"


@pytest.mark.asyncio
async def test_timeline_chronological_order(db, sample_incident):
    """Events in the timeline must be sorted by timestamp."""
    from services.timeline_builder import TimelineBuilder

    incident_id = sample_incident["incident_id"]
    builder = TimelineBuilder()
    timeline = await builder.build_timeline(db, incident_id)

    timestamps = [e.timestamp for e in timeline]
    assert timestamps == sorted(timestamps), "Timeline must be chronologically sorted"


@pytest.mark.asyncio
async def test_cascade_detection_commit_before_error(db, sample_incident):
    """Commits followed by errors within 10 min should have correlation_ids."""
    from services.timeline_builder import TimelineBuilder

    incident_id = sample_incident["incident_id"]
    builder = TimelineBuilder()
    timeline = await builder.build_timeline(db, incident_id)

    commit_events = [e for e in timeline if e.event_type == "commit"]
    correlated = [e for e in commit_events if e.correlation_id]

    # Our sample has a commit 5 min before errors → should detect cascade
    assert len(correlated) > 0, "Commit near errors should have a correlation_id"


@pytest.mark.asyncio
async def test_empty_incident_timeline(db):
    """Timeline for an incident with no data should be empty."""
    from services.timeline_builder import TimelineBuilder
    from models.incident import Incident

    incident = Incident(title="Empty Incident", description="", severity="P3")
    db.add(incident)
    await db.flush()

    builder = TimelineBuilder()
    timeline = await builder.build_timeline(db, incident.id)

    assert timeline == [], "Empty incident should produce empty timeline"
