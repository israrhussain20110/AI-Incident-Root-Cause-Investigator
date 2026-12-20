"""
Embedding Service — generates text embeddings using sentence-transformers (local).
No API calls needed. Model runs entirely on CPU.
"""

from __future__ import annotations

import asyncio
from typing import Optional

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models.log_entry import LogEntry
from models.git_commit import GitCommit
from models.alert import MonitoringAlert

logger = structlog.get_logger()

# Lazy-loaded to avoid import cost on startup
_model = None


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(settings.embedding_model)
        logger.info("embedding_model_loaded", model=settings.embedding_model)
    return _model


class EmbeddingService:
    """Generate embeddings for incident data using local sentence-transformers."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a list of texts."""
        if not texts:
            return []
        try:
            model = _get_model()
            embeddings = model.encode(texts, show_progress_bar=False, convert_to_numpy=True)
            return embeddings.tolist()
        except Exception as e:
            logger.warning("embedding_generation_failed", error=str(e))
            return []

    async def embed_texts_async(self, texts: list[str]) -> list[list[float]]:
        """Run CPU-bound embedding generation off the main event loop."""
        return await asyncio.to_thread(self.embed_texts, texts)

    def embed_single(self, text: str) -> list[float]:
        """Generate embedding for a single text."""
        result = self.embed_texts([text])
        return result[0] if result else []

    async def embed_single_async(self, text: str) -> list[float]:
        """Run single embedding generation off the main event loop."""
        return await asyncio.to_thread(self.embed_single, text)

    async def embed_incident_data(
        self,
        db: AsyncSession,
        incident_id: str,
        clusters: list,
        vector_store,
    ) -> dict:
        """
        Embed all incident artifacts and store in vector DB.
        Returns counts of items embedded per collection.
        """
        counts = {"log_clusters": 0, "commits": 0, "alerts": 0}

        # ── Embed log cluster summaries ──────────────────────────────────
        cluster_docs = []
        cluster_ids = []
        cluster_metadata = []
        for c in clusters:
            text = f"[{c.level}] {c.summary} (burst_factor={c.burst_factor:.1f})"
            cluster_docs.append(text)
            cluster_ids.append(c.id)
            cluster_metadata.append({
                "incident_id": incident_id,
                "type": "log_cluster",
                "level": c.level,
                "entry_count": c.size,
                "burst_factor": c.burst_factor,
            })

        if cluster_docs:
            embeddings = await self.embed_texts_async(cluster_docs)
            if embeddings:
                await vector_store.add_documents(
                    collection="log_clusters",
                    ids=cluster_ids,
                    documents=cluster_docs,
                    embeddings=embeddings,
                    metadatas=cluster_metadata,
                )
                counts["log_clusters"] = len(cluster_docs)

        # ── Embed commit messages ────────────────────────────────────────
        commit_result = await db.execute(
            select(GitCommit).where(GitCommit.incident_id == incident_id)
        )
        commits = commit_result.scalars().all()

        if commits:
            commit_docs = []
            commit_ids = []
            commit_metadata = []
            for c in commits:
                text = f"Commit by {c.author}: {c.message}"
                if c.files_changed:
                    text += f" | Files: {c.files_changed}"
                if c.diff_summary:
                    text += f" | Diff: {c.diff_summary[:200]}"
                commit_docs.append(text)
                commit_ids.append(c.id)
                commit_metadata.append({
                    "incident_id": incident_id,
                    "type": "commit",
                    "sha": c.sha,
                    "author": c.author,
                })

            embeddings = await self.embed_texts_async(commit_docs)
            if embeddings:
                await vector_store.add_documents(
                    collection="commits",
                    ids=commit_ids,
                    documents=commit_docs,
                    embeddings=embeddings,
                    metadatas=commit_metadata,
                )
                counts["commits"] = len(commit_docs)

        # ── Embed alert descriptions ────────────────────────────────────
        alert_result = await db.execute(
            select(MonitoringAlert).where(MonitoringAlert.incident_id == incident_id)
        )
        alerts = alert_result.scalars().all()

        if alerts:
            alert_docs = []
            alert_ids = []
            alert_metadata = []
            for a in alerts:
                text = f"[{a.severity}] {a.alert_name}: {a.description or ''}"
                if a.metric_name:
                    text += f" | {a.metric_name}={a.metric_value}"
                alert_docs.append(text)
                alert_ids.append(a.id)
                alert_metadata.append({
                    "incident_id": incident_id,
                    "type": "alert",
                    "severity": a.severity,
                    "source": a.source,
                })

            embeddings = await self.embed_texts_async(alert_docs)
            if embeddings:
                await vector_store.add_documents(
                    collection="alerts",
                    ids=alert_ids,
                    documents=alert_docs,
                    embeddings=embeddings,
                    metadatas=alert_metadata,
                )
                counts["alerts"] = len(alert_docs)

        logger.info("incident_data_embedded", incident_id=incident_id, **counts)
        return counts
