"""
RAG Service — retrieves relevant context from the vector store
for root cause analysis.
"""

from __future__ import annotations

from typing import Optional

import structlog

from config import settings
from services.embedding_service import EmbeddingService
from services.vector_store import VectorStoreInterface

logger = structlog.get_logger()


class RAGService:
    """
    Retrieval-Augmented Generation service.
    Queries vector store for relevant context to feed the RCA agent.
    """

    def __init__(
        self,
        vector_store: VectorStoreInterface,
        embedding_service: EmbeddingService,
    ) -> None:
        self.vector_store = vector_store
        self.embedding_service = embedding_service
        self.top_k = settings.rag_top_k

    async def retrieve_context(
        self,
        incident_summary: str,
        incident_id: str,
    ) -> dict[str, list[dict]]:
        """
        Retrieve relevant context from all collections.
        Returns dict of collection_name → list of relevant documents.
        """
        query_embedding = await self.embedding_service.embed_single_async(incident_summary)
        if not query_embedding:
            return {}

        context: dict[str, list[dict]] = {}

        for collection in ["log_clusters", "commits", "alerts", "past_incidents"]:
            try:
                if collection == "past_incidents":
                    where = {"incident_id": {"$ne": incident_id}}
                else:
                    where = {"incident_id": incident_id}

                results = await self.vector_store.query_similar(
                    collection=collection,
                    query_embedding=query_embedding,
                    top_k=self.top_k,
                    where=where,
                )
                # Defense-in-depth client-side isolation in case a backend ignores `where`
                if collection == "past_incidents":
                    results = [
                        r for r in results
                        if r.get("metadata", {}).get("incident_id") != incident_id
                    ]
                else:
                    results = [
                        r for r in results
                        if r.get("metadata", {}).get("incident_id") in (None, incident_id)
                    ]
                if results:
                    context[collection] = results
            except Exception as e:
                logger.warning(
                    "rag_collection_failed",
                    collection=collection,
                    error=str(e),
                )

        logger.info(
            "rag_context_retrieved",
            incident_id=incident_id,
            collections=list(context.keys()),
            total_docs=sum(len(v) for v in context.values()),
        )
        return context

    def format_context_for_prompt(
        self, context: dict[str, list[dict]]
    ) -> str:
        """Format retrieved context into a readable prompt section."""
        parts = []

        if "past_incidents" in context:
            parts.append("### Similar Past Incidents")
            for doc in context["past_incidents"]:
                parts.append(f"- {doc['document']}")
                dist = doc.get("distance", 0)
                parts.append(f"  (similarity: {1 - dist:.2f})")

        if "log_clusters" in context:
            parts.append("\n### Related Log Clusters")
            for doc in context["log_clusters"]:
                meta = doc.get("metadata", {})
                parts.append(
                    f"- [{meta.get('level', 'INFO')}] {doc['document'][:200]}"
                )

        if "commits" in context:
            parts.append("\n### Related Code Changes")
            for doc in context["commits"]:
                parts.append(f"- {doc['document'][:200]}")

        if "alerts" in context:
            parts.append("\n### Related Alerts")
            for doc in context["alerts"]:
                parts.append(f"- {doc['document'][:200]}")

        return "\n".join(parts) if parts else "No additional context available."
