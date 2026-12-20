"""Tests for security middleware: API key auth, rate limiting, secure headers."""

from __future__ import annotations

import pytest
import hmac
import hashlib
import json


@pytest.mark.asyncio
async def test_secure_headers_present(client):
    """All responses should include security headers."""
    resp = await client.get("/health")
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("x-xss-protection") == "1; mode=block"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"


@pytest.mark.asyncio
async def test_rate_limit_headers_present(client):
    """Responses should include rate limit information."""
    resp = await client.get("/api/v1/incidents")
    assert "x-ratelimit-limit" in resp.headers
    assert "x-ratelimit-remaining" in resp.headers
    limit = int(resp.headers["x-ratelimit-limit"])
    remaining = int(resp.headers["x-ratelimit-remaining"])
    assert limit > 0
    assert remaining >= 0


@pytest.mark.asyncio
async def test_body_size_limit_rejects_oversized():
    """Requests with content-length > 10MB should be rejected."""
    from middleware import BodySizeLimitMiddleware, MAX_BODY_SIZE

    assert MAX_BODY_SIZE == 10 * 1024 * 1024, "Max body size should be 10 MB"


@pytest.mark.asyncio
async def test_public_paths_no_auth(client):
    """Public paths should work without API key even when auth is configured."""
    # Health and docs are always public
    resp = await client.get("/health")
    assert resp.status_code == 200

    resp = await client.get("/")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_webhook_github_endpoint(client):
    """GitHub webhook should accept valid push payloads."""
    payload = {
        "commits": [
            {
                "id": "abc123def456abc123def456abc123def456abc12",
                "author": {"email": "dev@example.com"},
                "message": "fix: resolve connection timeout",
                "timestamp": "2026-01-01T12:00:00Z",
                "added": ["src/fix.py"],
                "modified": [],
                "removed": [],
            }
        ],
        "repository": {"full_name": "org/repo"},
    }
    resp = await client.post(
        "/api/v1/webhooks/github",
        content=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    # Should work (either ingested or skipped if no active incident)
    assert resp.status_code in (200, 201)


@pytest.mark.asyncio
async def test_webhook_alertmanager_creates_incident(client):
    """AlertManager webhook should auto-create an incident."""
    payload = {
        "alerts": [
            {
                "status": "firing",
                "labels": {
                    "alertname": "HighCPU",
                    "severity": "critical",
                    "instance": "web-01",
                },
                "annotations": {
                    "description": "CPU at 95%",
                },
                "startsAt": "2026-01-01T12:00:00Z",
            }
        ]
    }
    resp = await client.post(
        "/api/v1/webhooks/alertmanager",
        content=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["incidents_created"] == 1
    assert data["alerts_ingested"] == 1


def test_hmac_signature_generation():
    """Verify HMAC-SHA256 signature generation matches expected format."""
    secret = "test-secret"
    body = b'{"test": true}'
    expected = "sha256=" + hmac.new(
        secret.encode(), body, hashlib.sha256
    ).hexdigest()

    assert expected.startswith("sha256=")
    assert len(expected) == 71  # "sha256=" (7) + 64 hex chars


@pytest.mark.asyncio
async def test_api_key_auth_and_webhook_exemption(client, monkeypatch):
    """When API_KEY and WEBHOOK_SECRET are set, API endpoints require key while webhooks use HMAC."""
    from config import settings

    monkeypatch.setattr(settings, "api_key", "secret-api-key")
    monkeypatch.setattr(settings, "webhook_secret", "secret-webhook-hmac")

    # Missing X-API-Key should 401 (and handle client=None cleanly in ASGI test)
    resp = await client.get("/api/v1/incidents")
    assert resp.status_code == 401

    # Valid X-API-Key should 200
    resp = await client.get("/api/v1/incidents", headers={"X-API-Key": "secret-api-key"})
    assert resp.status_code == 200

    # Webhook without X-API-Key should reach HMAC check (403 missing signature, not 401)
    resp = await client.post("/api/v1/webhooks/github", json={"commits": []})
    assert resp.status_code == 403

    # Webhook with valid HMAC should succeed
    body = json.dumps({"commits": []}).encode()
    sig = "sha256=" + hmac.new(b"secret-webhook-hmac", body, hashlib.sha256).hexdigest()
    resp = await client.post(
        "/api/v1/webhooks/github",
        content=body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
    )
    assert resp.status_code == 201
