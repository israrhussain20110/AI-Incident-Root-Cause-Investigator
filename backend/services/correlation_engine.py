"""
Deterministic Correlation Engine — rule-based scoring that runs WITHOUT any LLM.
Produces ranked candidates with transparent, explainable scores.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Optional

import structlog
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models.log_entry import LogEntry
from models.git_commit import GitCommit
from models.alert import MonitoringAlert
from schemas.hypothesis import TimelineEvent

logger = structlog.get_logger()


class CorrelationCandidate:
    """A scored candidate root cause identified by deterministic rules."""

    __slots__ = (
        "id", "source_type", "title", "description", "total_score",
        "score_breakdown", "evidence_ids", "evidence_labels", "related_events"
    )

    def __init__(self, source_id: str, source_type: str, title: str, description: str):
        self.id = source_id
        self.source_type = source_type  # commit | alert | log_cluster
        self.title = title
        self.description = description
        self.total_score: float = 0.0
        self.score_breakdown: dict[str, float] = {}
        self.evidence_ids: list[str] = []
        self.evidence_labels: list[str] = []
        self.related_events: list[str] = []

    def add_signal(
        self,
        signal_name: str,
        score: float,
        evidence_id: str = "",
        evidence_label: str = "",
    ) -> None:
        self.score_breakdown[signal_name] = score
        self.total_score += score
        if evidence_id and evidence_id not in self.evidence_ids:
            self.evidence_ids.append(evidence_id)
        label = evidence_label or f"{signal_name.replace('_', ' ')} (+{score:.1f})"
        if label not in self.evidence_labels:
            self.evidence_labels.append(label)


class CorrelationEngine:
    """
    Deterministic scoring engine.
    Applies rule-based heuristics to produce ranked candidates.
    This layer ALWAYS runs, regardless of LLM availability.
    """

    # Scoring weights
    DEPLOYMENT_PROXIMITY_SCORE = 30
    SERVICE_MATCH_SCORE = 25
    CONFIG_CHANGE_SCORE = 20
    ALERT_PRECEDENCE_SCORE = 20
    LOG_BURST_SCORE = 15
    RISKY_DIFF_SCORE = 15
    SERVICE_DEPENDENCY_SCORE = 15
    ERROR_ESCALATION_SCORE = 10

    CONFIG_FILE_PATTERNS = (
        ".yml", ".yaml", ".json", ".toml", ".env", ".ini", ".conf",
        "dockerfile", "nginx", "config/",
    )
    RISKY_DIFF_KEYWORDS = (
        "max_connections", "pool_size", "max_pool", "timeout", "retry",
        "secret", "jwt_secret", "heap", "memory", "oom", "eviction",
        "upstream", "rate_limit", "circuit_breaker",
    )

    async def correlate(
        self,
        db: AsyncSession,
        incident_id: str,
        timeline: list[TimelineEvent],
    ) -> list[CorrelationCandidate]:
        """Run all correlation rules and return ranked candidates."""

        candidates: dict[str, CorrelationCandidate] = {}

        # Gather data
        commits = await self._get_commits(db, incident_id)
        alerts = await self._get_alerts(db, incident_id)
        error_entries = await self._get_error_entries(db, incident_id)
        log_clusters = self._extract_clusters(timeline)

        # ── Rule 1: Deployment Proximity ─────────────────────────────────
        error_times = [self._ensure_aware(e.timestamp) for e in error_entries if e.timestamp]
        if error_times:
            first_error = min(error_times)
            for commit in commits:
                commit_ts = self._ensure_aware(commit.timestamp)
                if not commit_ts:
                    continue
                delta = abs((first_error - commit_ts).total_seconds())
                if delta <= 600:  # Within ±10 minutes
                    cand = self._get_or_create_candidate(
                        candidates, commit.id, "commit",
                        f"Commit {commit.sha[:8]}: {commit.message[:100]}",
                        f"Deployed by {commit.author}"
                    )
                    proximity_factor = max(0, 1 - (delta / 600))  # Higher = closer
                    score = self.DEPLOYMENT_PROXIMITY_SCORE * proximity_factor
                    cand.add_signal(
                        "deployment_proximity",
                        round(score, 1),
                        commit.id,
                        f"commit {commit.sha[:8]} deployed {int(round(delta))}s from first error",
                    )

        # ── Rule 2: Service Match, Dependency Graph & Config Change ──────
        error_sources = {e.source for e in error_entries if e.source}
        alert_sources = {a.source for a in alerts if a.source}
        all_sources = error_sources | alert_sources
        dep_map = self._load_service_dependencies()
        upstream_deps: set[str] = set()
        for src in all_sources:
            upstream_deps.update(dep_map.get(src.lower(), []))

        for commit in commits:
            files: list[str] = []
            if commit.files_changed:
                try:
                    files = json.loads(commit.files_changed)
                except (json.JSONDecodeError, TypeError):
                    files = []

                for source in all_sources:
                    if any(source.lower() in f.lower() for f in files):
                        cand = self._get_or_create_candidate(
                            candidates, commit.id, "commit",
                            f"Commit {commit.sha[:8]}: {commit.message[:100]}",
                            f"Changed files matching error/alert source: {source}"
                        )
                        cand.add_signal(
                            "service_match",
                            self.SERVICE_MATCH_SCORE,
                            commit.id,
                            f"commit {commit.sha[:8]} touches {source}",
                        )
                        break

                if upstream_deps:
                    for dep in upstream_deps:
                        if any(dep.lower() in f.lower() for f in files):
                            cand = self._get_or_create_candidate(
                                candidates, commit.id, "commit",
                                f"Commit {commit.sha[:8]}: {commit.message[:100]}",
                                f"Changed upstream dependency matching: {dep}"
                            )
                            cand.add_signal(
                                "service_dependency",
                                self.SERVICE_DEPENDENCY_SCORE,
                                commit.id,
                                f"commit {commit.sha[:8]} modifies upstream dependency {dep}",
                            )
                            break

                config_files = [
                    f for f in files
                    if any(pat in f.lower() for pat in self.CONFIG_FILE_PATTERNS)
                ]
                if config_files:
                    cand = self._get_or_create_candidate(
                        candidates, commit.id, "commit",
                        f"Commit {commit.sha[:8]}: {commit.message[:100]}",
                        f"Modified config files: {', '.join(config_files[:3])}"
                    )
                    cand.add_signal(
                        "config_change_detected",
                        self.CONFIG_CHANGE_SCORE,
                        commit.id,
                        f"commit {commit.sha[:8]} changed config {', '.join(config_files[:2])}",
                    )

            diff_text = f"{commit.message or ''} {commit.diff_summary or ''}".lower()
            matched_kw = [kw for kw in self.RISKY_DIFF_KEYWORDS if kw in diff_text]
            if matched_kw:
                cand = self._get_or_create_candidate(
                    candidates, commit.id, "commit",
                    f"Commit {commit.sha[:8]}: {commit.message[:100]}",
                    f"Risky change keywords: {', '.join(matched_kw[:3])}"
                )
                cand.add_signal(
                    "risky_diff_pattern",
                    self.RISKY_DIFF_SCORE,
                    commit.id,
                    f"commit {commit.sha[:8]} matches risky keyword(s): {', '.join(matched_kw[:2])}",
                )

        # ── Rule 3: Alert Precedence ─────────────────────────────────────
        error_clusters = [c for c in log_clusters if c.get("severity") in ("ERROR", "FATAL", "CRITICAL")]
        for alert in alerts:
            for cluster in error_clusters:
                cluster_ts = self._ensure_aware(cluster.get("timestamp"))
                alert_ts = self._ensure_aware(alert.timestamp)
                if cluster_ts and alert_ts and alert_ts < cluster_ts:
                    delta = (cluster_ts - alert_ts).total_seconds()
                    if 0 < delta <= 600:
                        cand = self._get_or_create_candidate(
                            candidates, alert.id, "alert",
                            alert.alert_name,
                            alert.description or f"{alert.metric_name}={alert.metric_value}"
                        )
                        cand.add_signal(
                            "alert_precedence",
                            self.ALERT_PRECEDENCE_SCORE,
                            cluster["id"],
                        )
                        break

        # ── Rule 4: Log Burst Intensity ──────────────────────────────────
        for cluster in log_clusters:
            burst = cluster.get("burst_factor", 1.0)
            if burst >= 5.0:
                cand = self._get_or_create_candidate(
                    candidates, cluster["id"], "log_cluster",
                    f"Log Burst ({cluster.get('entry_count', 0)} entries)",
                    cluster.get("description", "")
                )
                intensity_factor = min(burst / 10.0, 1.0)
                cand.add_signal(
                    "log_burst_intensity",
                    round(self.LOG_BURST_SCORE * intensity_factor, 1),
                    cluster["id"],
                )

        # ── Rule 5: Error Level Escalation ───────────────────────────────
        levels = [e.level for e in error_entries if e.level]
        if levels:
            has_escalation = False
            level_order = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3, "FATAL": 4, "CRITICAL": 4}
            prev_level = 0
            for lvl in levels:
                curr = level_order.get(lvl, 0)
                if curr > prev_level and prev_level > 0:
                    has_escalation = True
                    break
                prev_level = max(prev_level, curr)

            if has_escalation:
                # Apply escalation score to the highest-scoring commit candidate
                commit_candidates = [c for c in candidates.values() if c.source_type == "commit"]
                if commit_candidates:
                    best = max(commit_candidates, key=lambda c: c.total_score)
                    best.add_signal("error_escalation", self.ERROR_ESCALATION_SCORE)

        # Sort by total score descending
        ranked = sorted(candidates.values(), key=lambda c: c.total_score, reverse=True)

        logger.info(
            "correlation_completed",
            incident_id=incident_id,
            candidates=len(ranked),
            top_score=ranked[0].total_score if ranked else 0,
        )
        return ranked

    # ── Data loaders ─────────────────────────────────────────────────────

    async def _get_commits(self, db: AsyncSession, incident_id: str) -> list:
        result = await db.execute(
            select(GitCommit)
            .where(GitCommit.incident_id == incident_id)
            .order_by(GitCommit.timestamp.asc())
        )
        return list(result.scalars().all())

    async def _get_alerts(self, db: AsyncSession, incident_id: str) -> list:
        result = await db.execute(
            select(MonitoringAlert)
            .where(MonitoringAlert.incident_id == incident_id)
            .order_by(MonitoringAlert.timestamp.asc())
        )
        return list(result.scalars().all())

    async def _get_error_entries(self, db: AsyncSession, incident_id: str) -> list:
        result = await db.execute(
            select(LogEntry)
            .where(
                LogEntry.incident_id == incident_id,
                LogEntry.level.in_(["ERROR", "FATAL", "CRITICAL", "WARN"]),
            )
            .order_by(LogEntry.timestamp.asc().nullslast())
        )
        return list(result.scalars().all())

    def _extract_clusters(self, timeline: list[TimelineEvent]) -> list[dict]:
        return [
            {
                "id": e.id,
                "timestamp": e.timestamp,
                "severity": e.severity,
                "description": e.description,
                "entry_count": e.metadata.get("entry_count", 0) if e.metadata else 0,
                "burst_factor": e.metadata.get("burst_factor", 1.0) if e.metadata else 1.0,
            }
            for e in timeline
            if e.event_type == "log_cluster"
        ]

    @staticmethod
    def _get_or_create_candidate(
        candidates: dict, source_id: str, source_type: str,
        title: str, description: str,
    ) -> CorrelationCandidate:
        if source_id not in candidates:
            candidates[source_id] = CorrelationCandidate(
                source_id, source_type, title, description
            )
        return candidates[source_id]

    @staticmethod
    def _ensure_aware(dt: Optional[datetime]) -> Optional[datetime]:
        """Ensure a datetime is timezone-aware (default to UTC if naive)."""
        if dt is None:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt

    @staticmethod
    def _load_service_dependencies() -> dict[str, list[str]]:
        if not settings.service_dependencies:
            return {}
        try:
            raw = json.loads(settings.service_dependencies)
            if isinstance(raw, dict):
                return {
                    str(k).lower(): [str(v) for v in vals]
                    for k, vals in raw.items()
                    if isinstance(vals, list)
                }
        except (json.JSONDecodeError, TypeError):
            pass
        return {}
