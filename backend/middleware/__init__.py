"""
Security middleware and dependencies for the IRCA backend.
Provides: API key authentication, rate limiting, secure headers, body size limiting,
and webhook HMAC verification.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from collections import defaultdict

import structlog
from fastapi import HTTPException, Request, Response, WebSocket
from starlette.middleware.base import BaseHTTPMiddleware

from config import settings

logger = structlog.get_logger()

# ── Public paths (no API key required) ───────────────────────────────────

PUBLIC_PATHS: set[str] = {
    "/health",
    "/ready",
    "/metrics",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/",
}

WEBHOOK_PATHS: set[str] = {
    "/api/v1/webhooks/github",
    "/api/v1/webhooks/alertmanager",
}


# ── API Key Authentication Middleware ────────────────────────────────────

class APIKeyMiddleware(BaseHTTPMiddleware):
    """
    Validates X-API-Key header on every non-public request.
    If settings.api_key is None, auth is disabled (local dev mode).
    Webhook endpoints authenticate via HMAC signature when WEBHOOK_SECRET is set.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip if no API key configured (dev mode)
        if not settings.api_key:
            return await call_next(request)

        # Skip public paths and WebSocket upgrades (WebSockets verified in handler)
        path = request.url.path
        if path in PUBLIC_PATHS or request.scope.get("type") == "websocket":
            return await call_next(request)

        # Allow HMAC-authenticated webhooks through without X-API-Key
        if path in WEBHOOK_PATHS and settings.webhook_secret:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        api_key = request.headers.get("X-API-Key")
        if not api_key:
            logger.warning("auth_missing_key", path=path, ip=client_ip)
            return Response(
                content='{"detail":"Missing X-API-Key header"}',
                status_code=401,
                media_type="application/json",
            )

        if not hmac.compare_digest(api_key, settings.api_key):
            logger.warning("auth_invalid_key", path=path, ip=client_ip)
            return Response(
                content='{"detail":"Invalid API key"}',
                status_code=403,
                media_type="application/json",
            )

        return await call_next(request)


async def verify_websocket_api_key(websocket: WebSocket) -> bool:
    """
    Validate API key for WebSocket connections (via header or ?api_key= query param)
    when API_KEY authentication is enabled.
    """
    if not settings.api_key:
        return True

    candidate = (
        websocket.headers.get("X-API-Key")
        or websocket.query_params.get("api_key")
        or ""
    )
    if candidate and hmac.compare_digest(candidate, settings.api_key):
        return True

    logger.warning("ws_auth_rejected", path=websocket.url.path)
    await websocket.close(code=1008, reason="Unauthorized")
    return False


# ── Rate Limiting Middleware ─────────────────────────────────────────────

class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Sliding-window rate limiter per client IP with periodic stale-bucket pruning.
    Configurable via settings.rate_limit_per_minute.
    """

    def __init__(self, app, max_requests: int = 60, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window = window_seconds
        self._requests: dict[str, list[float]] = defaultdict(list)
        self._last_prune: float = time.time()

    def _prune_stale_ips(self, cutoff: float, now: float) -> None:
        if now - self._last_prune < self.window:
            return
        stale = [
            ip for ip, timestamps in self._requests.items()
            if not timestamps or timestamps[-1] <= cutoff
        ]
        for ip in stale:
            del self._requests[ip]
        self._last_prune = now

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip health checks
        if request.url.path in ("/health", "/ready"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        cutoff = now - self.window

        self._prune_stale_ips(cutoff, now)

        # Clean old entries for this IP
        self._requests[client_ip] = [
            ts for ts in self._requests[client_ip] if ts > cutoff
        ]

        if len(self._requests[client_ip]) >= self.max_requests:
            logger.warning(
                "rate_limit_exceeded",
                ip=client_ip,
                count=len(self._requests[client_ip]),
            )
            return Response(
                content='{"detail":"Rate limit exceeded. Try again later."}',
                status_code=429,
                media_type="application/json",
                headers={
                    "Retry-After": str(self.window),
                    "X-RateLimit-Limit": str(self.max_requests),
                },
            )

        self._requests[client_ip].append(now)
        response = await call_next(request)
        remaining = self.max_requests - len(self._requests[client_ip])
        response.headers["X-RateLimit-Limit"] = str(self.max_requests)
        response.headers["X-RateLimit-Remaining"] = str(max(remaining, 0))
        return response


# ── Secure Headers Middleware ────────────────────────────────────────────

class SecureHeadersMiddleware(BaseHTTPMiddleware):
    """Injects security headers into every response."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        # HSTS only if explicitly enabled (i.e., behind TLS termination)
        if request.headers.get("X-Forwarded-Proto") == "https":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response


# ── Request Body Size Limiter ────────────────────────────────────────────

MAX_BODY_SIZE = 10 * 1024 * 1024  # 10 MB


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject request bodies larger than MAX_BODY_SIZE (handles Content-Length & chunked)."""

    async def dispatch(self, request: Request, call_next) -> Response:
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_BODY_SIZE:
                    return Response(
                        content='{"detail":"Request body too large (max 10MB)"}',
                        status_code=413,
                        media_type="application/json",
                    )
            except ValueError:
                return Response(
                    content='{"detail":"Invalid Content-Length header"}',
                    status_code=400,
                    media_type="application/json",
                )
        elif request.method in ("POST", "PUT", "PATCH"):
            body = await request.body()
            if len(body) > MAX_BODY_SIZE:
                return Response(
                    content='{"detail":"Request body too large (max 10MB)"}',
                    status_code=413,
                    media_type="application/json",
                )
        return await call_next(request)


# ── Webhook Signature Verification (FastAPI Dependency) ──────────────────

async def verify_webhook_signature(request: Request) -> bytes:
    """
    FastAPI dependency that verifies HMAC-SHA256 signature on webhook payloads.
    Compatible with GitHub (X-Hub-Signature-256) and generic (X-Webhook-Signature).
    Returns the raw request body for further parsing.
    """
    if not settings.webhook_secret:
        # No secret configured; skip verification (dev mode)
        return await request.body()

    body = await request.body()

    # Try GitHub-style header first, then generic
    signature_header = (
        request.headers.get("X-Hub-Signature-256")
        or request.headers.get("X-Webhook-Signature")
    )

    if not signature_header:
        logger.warning("webhook_missing_signature", path=request.url.path)
        raise HTTPException(403, "Missing webhook signature header")

    digest = hmac.new(
        settings.webhook_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    expected_prefixed = f"sha256={digest}"

    candidate = signature_header.strip()
    is_valid = hmac.compare_digest(expected_prefixed, candidate) or (
        not candidate.startswith("sha256=") and hmac.compare_digest(digest, candidate)
    )
    if not is_valid:
        logger.warning("webhook_invalid_signature", path=request.url.path)
        raise HTTPException(403, "Invalid webhook signature")

    logger.info("webhook_signature_verified", path=request.url.path)
    return body
