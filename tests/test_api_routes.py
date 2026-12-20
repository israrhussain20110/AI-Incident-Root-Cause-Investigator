"""Integration tests for API routes."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_health_endpoint(client):
    """GET /health should always return 200."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_create_incident(client):
    """POST /api/v1/incidents should create and return an incident."""
    resp = await client.post("/api/v1/incidents", json={
        "title": "API Gateway Down",
        "description": "All API requests returning 502",
        "severity": "P1",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "API Gateway Down"
    assert data["severity"] == "P1"
    assert data["status"] == "open"
    assert "id" in data


@pytest.mark.asyncio
async def test_list_incidents(client):
    """GET /api/v1/incidents should return a list."""
    # Create two incidents
    await client.post("/api/v1/incidents", json={
        "title": "Incident A", "severity": "P2",
    })
    await client.post("/api/v1/incidents", json={
        "title": "Incident B", "severity": "P3",
    })

    resp = await client.get("/api/v1/incidents")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 2


@pytest.mark.asyncio
async def test_get_incident_detail(client):
    """GET /api/v1/incidents/{id} should return full incident."""
    create_resp = await client.post("/api/v1/incidents", json={
        "title": "Detail Test", "severity": "P2",
    })
    incident_id = create_resp.json()["id"]

    resp = await client.get(f"/api/v1/incidents/{incident_id}")
    assert resp.status_code == 200
    assert resp.json()["title"] == "Detail Test"


@pytest.mark.asyncio
async def test_get_incident_not_found(client):
    """GET /api/v1/incidents/{bad-id} should return 404."""
    resp = await client.get("/api/v1/incidents/nonexistent-id")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_update_incident(client):
    """PATCH /api/v1/incidents/{id} should update fields."""
    create_resp = await client.post("/api/v1/incidents", json={
        "title": "Original Title", "severity": "P3",
    })
    incident_id = create_resp.json()["id"]

    resp = await client.patch(f"/api/v1/incidents/{incident_id}", json={
        "title": "Updated Title",
        "severity": "P1",
    })
    assert resp.status_code == 200
    assert resp.json()["title"] == "Updated Title"
    assert resp.json()["severity"] == "P1"


@pytest.mark.asyncio
async def test_delete_incident(client):
    """DELETE /api/v1/incidents/{id} should return 204."""
    create_resp = await client.post("/api/v1/incidents", json={
        "title": "To Delete", "severity": "P4",
    })
    incident_id = create_resp.json()["id"]

    resp = await client.delete(f"/api/v1/incidents/{incident_id}")
    assert resp.status_code == 204

    # Verify it's gone
    get_resp = await client.get(f"/api/v1/incidents/{incident_id}")
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_integrations_endpoint(client):
    """GET /api/v1/integrations should return connector and LLM status."""
    resp = await client.get("/api/v1/integrations")
    assert resp.status_code == 200
    data = resp.json()
    assert "integrations" in data
    assert "llm" in data["integrations"]
    assert "elasticsearch" in data["integrations"]
    assert "github" in data["integrations"]
    assert "loki" in data["integrations"]


@pytest.mark.asyncio
async def test_resolve_and_learn_endpoint(client, monkeypatch):
    """POST /api/v1/incidents/{id}/resolve-and-learn should resolve and store postmortem."""
    create_resp = await client.post("/api/v1/incidents", json={
        "title": "Cache OOM", "severity": "P2",
    })
    incident_id = create_resp.json()["id"]

    # Avoid loading sentence-transformers model from network during unit test
    from services import embedding_service, vector_store
    monkeypatch.setattr(embedding_service.EmbeddingService, "embed_single", lambda self, t: [])

    class _DummyVS:
        async def add_documents(self, *args, **kwargs):
            return None

    monkeypatch.setattr(vector_store, "get_vector_store", lambda: _DummyVS())

    resp = await client.post(
        f"/api/v1/incidents/{incident_id}/resolve-and-learn",
        json={"fix_applied": "Added LRU eviction", "affected_services": ["cache-service"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "resolved"
    assert body["postmortem"]["resolution"] == "Added LRU eviction"
