"""Tests for the LogClusterer service."""

from __future__ import annotations

import pytest
from datetime import datetime, timedelta, timezone

from models.log_entry import LogEntry


@pytest.mark.asyncio
async def test_cluster_groups_similar_logs(db, sample_incident):
    """Logs with similar messages should be grouped into the same cluster."""
    from services.log_clusterer import LogClusterer

    incident_id = sample_incident["incident_id"]
    clusterer = LogClusterer(window_seconds=120, similarity_threshold=0.3)
    clusters = await clusterer.cluster_logs(db, incident_id)

    assert len(clusters) >= 1, "Should produce at least one cluster"

    # The 3 "Connection pool exhausted" messages should be in the same cluster
    pool_cluster = None
    for c in clusters:
        messages = [e.raw_text for e in c.entries]
        if any("pool exhausted" in m for m in messages):
            pool_cluster = c
            break

    assert pool_cluster is not None, "Should have a cluster with pool exhaustion logs"
    assert pool_cluster.size >= 2, "Similar messages should cluster together"


@pytest.mark.asyncio
async def test_cluster_detects_error_level(db, sample_incident):
    """Cluster level should reflect the highest severity log within it."""
    from services.log_clusterer import LogClusterer

    incident_id = sample_incident["incident_id"]
    clusterer = LogClusterer(window_seconds=300)
    clusters = await clusterer.cluster_logs(db, incident_id)

    # At least one cluster should be ERROR level (most logs are ERROR)
    error_clusters = [c for c in clusters if c.level == "ERROR"]
    assert len(error_clusters) > 0, "Should detect ERROR-level clusters"


@pytest.mark.asyncio
async def test_cluster_empty_incident(db):
    """Clustering an incident with no logs should return empty list."""
    from services.log_clusterer import LogClusterer
    from models.incident import Incident

    incident = Incident(title="Empty", description="", severity="P3")
    db.add(incident)
    await db.flush()

    clusterer = LogClusterer()
    clusters = await clusterer.cluster_logs(db, incident.id)
    assert clusters == []


@pytest.mark.asyncio
async def test_burst_factor_calculation(db, sample_incident):
    """Clusters with more entries than average should have burst_factor > 1."""
    from services.log_clusterer import LogClusterer

    incident_id = sample_incident["incident_id"]
    clusterer = LogClusterer(window_seconds=300, similarity_threshold=0.2)
    clusters = await clusterer.cluster_logs(db, incident_id)

    if len(clusters) > 1:
        burst_factors = [c.burst_factor for c in clusters]
        assert max(burst_factors) > 1.0, "Largest cluster should have burst > 1"


@pytest.mark.asyncio
async def test_time_window_segmentation():
    """Time segmentation should split entries into separate windows."""
    from services.log_clusterer import LogClusterer

    clusterer = LogClusterer(window_seconds=60)
    base = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    # Create entries spanning 3 minutes (should split into 3 windows)
    entries = []
    for i in range(6):
        entry = LogEntry(
            incident_id="test",
            raw_text=f"Log line {i}",
            timestamp=base + timedelta(seconds=i * 40),  # 0, 40, 80, 120, 160, 200s
        )
        entries.append(entry)

    windows = clusterer._segment_by_time(entries)
    assert len(windows) >= 2, f"Should split into multiple windows, got {len(windows)}"
