"""
Abstract Vector Store interface + ChromaDB implementation.
Designed for easy swap to Qdrant, pgvector, or Weaviate.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

import structlog

from config import settings

logger = structlog.get_logger()


class VectorStoreInterface(ABC):
    """
    Abstract vector store — swap implementations without changing
    any calling code. Senior-level abstraction.
    """

    @abstractmethod
    async def add_documents(
        self,
        collection: str,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> None:
        """Add documents with their embeddings to a collection."""

    @abstractmethod
    async def query_similar(
        self,
        collection: str,
        query_embedding: list[float],
        top_k: int = 5,
        where: Optional[dict] = None,
    ) -> list[dict[str, Any]]:
        """
        Query for similar documents.
        Returns list of dicts with: id, document, metadata, distance.
        """

    @abstractmethod
    async def delete_by_incident(self, incident_id: str) -> None:
        """Delete all documents belonging to an incident."""

    @abstractmethod
    async def health_check(self) -> bool:
        """Return True if the store is functional."""


class ChromaVectorStore(VectorStoreInterface):
    """ChromaDB implementation — embedded, no external server needed."""

    def __init__(self) -> None:
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        self._client = chromadb.Client(ChromaSettings(
            chroma_db_impl="duckdb+parquet",
            persist_directory=settings.chroma_persist_dir,
            anonymized_telemetry=False,
        ))
        self._collections: dict[str, Any] = {}
        logger.info("chromadb_initialized", persist_dir=settings.chroma_persist_dir)

    def _get_collection(self, name: str):
        if name not in self._collections:
            self._collections[name] = self._client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collections[name]

    async def add_documents(
        self,
        collection: str,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> None:
        coll = self._get_collection(collection)
        coll.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    async def query_similar(
        self,
        collection: str,
        query_embedding: list[float],
        top_k: int = 5,
        where: Optional[dict] = None,
    ) -> list[dict[str, Any]]:
        coll = self._get_collection(collection)

        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": top_k,
        }
        if where:
            kwargs["where"] = where

        try:
            results = coll.query(**kwargs)
        except Exception as e:
            logger.warning("chroma_query_failed", collection=collection, error=str(e))
            return []

        items = []
        if results and results.get("ids"):
            for i in range(len(results["ids"][0])):
                items.append({
                    "id": results["ids"][0][i],
                    "document": results["documents"][0][i] if results.get("documents") else "",
                    "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
                    "distance": results["distances"][0][i] if results.get("distances") else 0.0,
                })
        return items

    async def delete_by_incident(self, incident_id: str) -> None:
        for name in ["log_clusters", "commits", "alerts", "past_incidents"]:
            try:
                coll = self._get_collection(name)
                coll.delete(where={"incident_id": incident_id})
            except Exception:
                pass

    async def health_check(self) -> bool:
        try:
            self._client.heartbeat()
            return True
        except Exception:
            return False


# ── Singleton factory ────────────────────────────────────────────────────

_store: Optional[VectorStoreInterface] = None


def get_vector_store() -> VectorStoreInterface:
    """Get the configured vector store singleton."""
    global _store
    if _store is None:
        _store = ChromaVectorStore()
    return _store
