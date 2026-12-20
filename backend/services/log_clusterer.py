"""
Log Burst Clusterer — groups related log entries by time window + semantic similarity.
Uses TF-IDF vectors and cosine similarity for within-window grouping.
"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.log_entry import LogEntry

logger = structlog.get_logger()


_TEMPLATE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "<UUID>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b"), "<IP>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<HEX>"),
    (re.compile(r"\b[0-9a-fA-F]{12,}\b"), "<HASH>"),
    (re.compile(r"\b\d+(?:\.\d+)?(?:ms|s|us|ns|KB|MB|GB|%)\b"), "<METRIC>"),
    (re.compile(r"\b\d{3,}\b"), "<NUM>"),
]


def normalize_log_template(text: str) -> str:
    """Drain3-style template normalization so dynamic values cluster together."""
    out = text
    for pat, token in _TEMPLATE_PATTERNS:
        out = pat.sub(token, out)
    return out


class LogCluster:
    """Represents a group of related log entries."""

    __slots__ = ("id", "entries", "start_time", "end_time", "level", "summary",
                 "burst_factor")

    def __init__(self, cluster_id: str) -> None:
        self.id = cluster_id
        self.entries: list[LogEntry] = []
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.level: str = "INFO"
        self.summary: str = ""
        self.burst_factor: float = 1.0  # Ratio vs baseline frequency

    def add_entry(self, entry: LogEntry) -> None:
        self.entries.append(entry)
        if entry.timestamp:
            if not self.start_time or entry.timestamp < self.start_time:
                self.start_time = entry.timestamp
            if not self.end_time or entry.timestamp > self.end_time:
                self.end_time = entry.timestamp

    @property
    def size(self) -> int:
        return len(self.entries)


class LogClusterer:
    """
    Two-phase clustering:
    1. Time-window segmentation (configurable window size)
    2. TF-IDF + cosine similarity within each window
    """

    def __init__(
        self,
        window_seconds: int = 60,
        similarity_threshold: float = 0.3,
        burst_threshold: float = 5.0,
    ) -> None:
        self.window_seconds = window_seconds
        self.similarity_threshold = similarity_threshold
        self.burst_threshold = burst_threshold

    async def cluster_logs(
        self, db: AsyncSession, incident_id: str
    ) -> list[LogCluster]:
        """Load log entries for an incident, cluster them, and update cluster_ids."""

        result = await db.execute(
            select(LogEntry)
            .where(LogEntry.incident_id == incident_id)
            .order_by(LogEntry.timestamp.asc().nullslast(), LogEntry.line_number.asc())
        )
        entries = list(result.scalars().all())

        if not entries:
            return []

        # Phase 1: Time-window segmentation
        windows = self._segment_by_time(entries)

        # Phase 2: Semantic clustering within each window
        clusters: list[LogCluster] = []
        for window_entries in windows:
            window_clusters = self._cluster_within_window(window_entries)
            clusters.extend(window_clusters)

        # Detect burst clusters
        if clusters:
            avg_size = sum(c.size for c in clusters) / len(clusters)
            for c in clusters:
                c.burst_factor = c.size / max(avg_size, 1)

        # Assign the highest severity level to each cluster
        level_priority = {"FATAL": 5, "CRITICAL": 5, "ERROR": 4, "WARN": 3, "INFO": 2, "DEBUG": 1}
        for c in clusters:
            max_level = "INFO"
            max_priority = 0
            for e in c.entries:
                if e.level and level_priority.get(e.level, 0) > max_priority:
                    max_priority = level_priority[e.level]
                    max_level = e.level
            c.level = max_level

            # Generate summary from most common messages
            messages = [e.parsed_message or e.raw_text for e in c.entries[:5]]
            c.summary = " | ".join(messages[:3])

        # Persist cluster_ids back to DB
        for cluster in clusters:
            entry_ids = [e.id for e in cluster.entries]
            if entry_ids:
                await db.execute(
                    update(LogEntry)
                    .where(LogEntry.id.in_(entry_ids))
                    .values(cluster_id=cluster.id)
                )

        await db.flush()
        logger.info(
            "logs_clustered",
            incident_id=incident_id,
            total_entries=len(entries),
            clusters=len(clusters),
            bursts=sum(1 for c in clusters if c.burst_factor >= self.burst_threshold),
        )
        return clusters

    def _segment_by_time(self, entries: list[LogEntry]) -> list[list[LogEntry]]:
        """Split entries into time windows."""
        if not entries:
            return []

        # Separate timestamped and non-timestamped entries
        timestamped = [e for e in entries if e.timestamp]
        no_timestamp = [e for e in entries if not e.timestamp]

        if not timestamped:
            # All entries without timestamps → single window
            return [entries]

        windows: list[list[LogEntry]] = []
        current_window: list[LogEntry] = [timestamped[0]]
        window_start = self._ensure_aware(timestamped[0].timestamp)

        for entry in timestamped[1:]:
            entry_ts = self._ensure_aware(entry.timestamp)
            if (entry_ts - window_start).total_seconds() > self.window_seconds:
                windows.append(current_window)
                current_window = [entry]
                window_start = entry_ts
            else:
                current_window.append(entry)

        if current_window:
            windows.append(current_window)

        # Append non-timestamped entries to last window
        if no_timestamp and windows:
            windows[-1].extend(no_timestamp)
        elif no_timestamp:
            windows.append(no_timestamp)

        return windows

    def _cluster_within_window(
        self, entries: list[LogEntry]
    ) -> list[LogCluster]:
        """
        Use TF-IDF + cosine similarity to cluster semantically similar
        log entries within a time window.
        """
        if len(entries) <= 2:
            cluster = LogCluster(str(uuid.uuid4()))
            for e in entries:
                cluster.add_entry(e)
            return [cluster]

        messages = [
            normalize_log_template(e.parsed_message or e.raw_text)
            for e in entries
        ]

        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.metrics.pairwise import cosine_similarity

            vectorizer = TfidfVectorizer(
                max_features=500,
                stop_words="english",
                token_pattern=r"(?u)\b\w[\w./-]+\b",  # Include paths, IPs
            )
            tfidf_matrix = vectorizer.fit_transform(messages)
            sim_matrix = cosine_similarity(tfidf_matrix)
        except (ValueError, Exception):
            # Fallback if vectorization fails
            cluster = LogCluster(str(uuid.uuid4()))
            for e in entries:
                cluster.add_entry(e)
            return [cluster]

        # Greedy clustering
        assigned = [False] * len(entries)
        clusters: list[LogCluster] = []

        for i in range(len(entries)):
            if assigned[i]:
                continue

            cluster = LogCluster(str(uuid.uuid4()))
            cluster.add_entry(entries[i])
            assigned[i] = True

            for j in range(i + 1, len(entries)):
                if not assigned[j] and sim_matrix[i, j] >= self.similarity_threshold:
                    cluster.add_entry(entries[j])
                    assigned[j] = True

            clusters.append(cluster)

        return clusters

    @staticmethod
    def _ensure_aware(dt: datetime) -> datetime:
        """Normalize naive datetimes (e.g. from SQLite) to UTC-aware."""
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt
