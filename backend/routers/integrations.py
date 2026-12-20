"""
Integrations router — status dashboard and connectivity testing for external connectors.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter

from config import settings
from services.connectors.log_connector import LogConnector
from services.connectors.github_connector import GitHubConnector

logger = structlog.get_logger()

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("")
async def list_integrations() -> dict:
    """Return the status of all configured external integrations."""
    log_conn = LogConnector()
    gh_conn = GitHubConnector()

    integrations = {
        "llm": {
            "configured": settings.llm_available,
            "provider": settings.effective_llm_provider,
            "model": settings.effective_llm_model,
            "fast_model": settings.effective_llm_fast_model,
            "fallback_models": settings.effective_llm_fallback_models,
            "base_url": _mask_url(settings.effective_llm_base_url),
        },
        "elasticsearch": {
            "configured": bool(settings.elasticsearch_url),
            "url": _mask_url(settings.elasticsearch_url),
            "index": settings.elasticsearch_index,
        },
        "loki": {
            "configured": bool(settings.loki_url),
            "url": _mask_url(settings.loki_url),
        },
        "github": {
            "configured": gh_conn.is_configured,
            "repos": [r.strip() for r in settings.github_repos.split(",") if r.strip()] if settings.github_repos else [],
            "token_set": bool(settings.github_token),
        },
        "slack": {
            "configured": bool(settings.slack_webhook_url),
        },
        "log_connector_active": log_conn.is_configured,
        "lookback_window_minutes": settings.connector_lookback_minutes,
    }

    return {"integrations": integrations}


@router.post("/test/{provider}")
async def test_integration(provider: str) -> dict:
    """Test connectivity to a specific integration provider."""
    import httpx
    from datetime import datetime, timezone

    if provider == "llm":
        if not settings.llm_available:
            return {"status": "error", "message": "No LLM / OpenRouter API key configured"}
        try:
            from services.llm_client import LLMClient
            llm = LLMClient()
            reply = await llm.complete(
                messages=[{"role": "user", "content": "Reply with OK"}],
                temperature=0.0,
                max_tokens=10,
            )
            if reply:
                return {
                    "status": "ok",
                    "provider": settings.effective_llm_provider,
                    "model": settings.effective_llm_model,
                }
            return {"status": "error", "message": "LLM request failed or returned empty"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    elif provider == "elasticsearch":
        if not settings.elasticsearch_url:
            return {"status": "error", "message": "Elasticsearch URL not configured"}
        try:
            headers: dict[str, str] = {}
            if settings.elasticsearch_token:
                headers["Authorization"] = f"Bearer {settings.elasticsearch_token}"
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(settings.elasticsearch_url, headers=headers)
            return {
                "status": "ok" if resp.status_code == 200 else "error",
                "http_status": resp.status_code,
            }
        except Exception as e:
            return {"status": "error", "message": str(e)}

    elif provider == "loki":
        if not settings.loki_url:
            return {"status": "error", "message": "Loki URL not configured"}
        try:
            headers = {}
            if settings.loki_token:
                headers["Authorization"] = f"Bearer {settings.loki_token}"
            url = f"{settings.loki_url.rstrip('/')}/ready"
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(url, headers=headers)
            return {
                "status": "ok" if resp.status_code == 200 else "error",
                "http_status": resp.status_code,
            }
        except Exception as e:
            return {"status": "error", "message": str(e)}

    elif provider == "github":
        if not settings.github_token:
            return {"status": "error", "message": "GitHub token not configured"}
        try:
            headers = {
                "Authorization": f"token {settings.github_token}",
                "Accept": "application/vnd.github.v3+json",
            }
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get("https://api.github.com/user", headers=headers)
                if resp.status_code != 200:
                    return {"status": "error", "http_status": resp.status_code}
                user = resp.json()
                repo_checks: dict[str, str] = {}
                if settings.github_repos:
                    for repo in [r.strip() for r in settings.github_repos.split(",") if r.strip()]:
                        r_resp = await client.get(f"https://api.github.com/repos/{repo}", headers=headers)
                        repo_checks[repo] = "ok" if r_resp.status_code == 200 else f"http_{r_resp.status_code}"
                return {
                    "status": "ok",
                    "github_user": user.get("login"),
                    "scopes": resp.headers.get("X-OAuth-Scopes", ""),
                    "repo_checks": repo_checks,
                }
        except Exception as e:
            return {"status": "error", "message": str(e)}

    return {"status": "error", "message": f"Unknown provider: {provider}"}


def _mask_url(url: str | None) -> str | None:
    """Mask credentials in URLs for safe display."""
    if not url:
        return None
    if "@" in url:
        # Mask user:pass@host patterns
        parts = url.split("@")
        return f"***@{parts[-1]}"
    return url
