"""
Abstract Vector Store interface + ChromaDB implementation.
Designed for easy swap to Qdrant, pgvector, or Weaviate.
"""

from __future__ import annotations

import asyncio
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
        self._client = chromadb.PersistentClient(path=str(settings.chroma_persist_dir))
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
        await asyncio.to_thread(
            coll.upsert,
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
            results = await asyncio.to_thread(coll.query, **kwargs)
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


# ── Graceful fallback when ChromaDB is unavailable locally ──────────────

class InMemoryVectorStore(VectorStoreInterface):
    """Minimal fallback store used when chromadb is not installed in local dev."""

    def __init__(self) -> None:
        self._docs: dict[str, dict[str, dict[str, Any]]] = {}

    async def add_documents(
        self,
        collection: str,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> None:
        bucket = self._docs.setdefault(collection, {})
        for doc_id, doc, meta in zip(ids, documents, metadatas):
            bucket[doc_id] = {"id": doc_id, "document": doc, "metadata": meta, "distance": 0.0}

    async def query_similar(
        self,
        collection: str,
        query_embedding: list[float],
        top_k: int = 5,
        where: Optional[dict] = None,
    ) -> list[dict[str, Any]]:
        bucket = self._docs.get(collection, {})
        items = list(bucket.values())
        if where:
            for k, v in where.items():
                if isinstance(v, dict) and "$ne" in v:
                    items = [it for it in items if it.get("metadata", {}).get(k) != v["$ne"]]
                else:
                    items = [it for it in items if it.get("metadata", {}).get(k) == v]
        return items[:top_k]

    async def delete_by_incident(self, incident_id: str) -> None:
        for bucket in self._docs.values():
            to_del = [k for k, v in bucket.items() if v.get("metadata", {}).get("incident_id") == incident_id]
            for k in to_del:
                del bucket[k]

    async def health_check(self) -> bool:
        return True


# ── Singleton factory ────────────────────────────────────────────────────

_store: Optional[VectorStoreInterface] = None


def get_vector_store() -> VectorStoreInterface:
    """Get the configured vector store singleton (falls back if chromadb is missing)."""
    global _store
    if _store is None:
        try:
            _store = ChromaVectorStore()
        except ImportError:
            logger.warning("chromadb_not_installed_using_in_memory_fallback")
            _store = InMemoryVectorStore()
    return _store
