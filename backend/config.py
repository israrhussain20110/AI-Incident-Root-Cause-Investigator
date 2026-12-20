"""
Application configuration via pydantic-settings.
All values sourced from environment variables / .env file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration — every setting has a safe default for local dev."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App Environment ──────────────────────────────────────────────────
    app_env: str = "development"  # development | staging | production

    # ── LLM (OpenAI, OpenRouter, DeepSeek, or any OpenAI-compatible API) ─
    llm_provider: str = "auto"  # auto | openai | openrouter | deepseek | custom
    llm_api_key: Optional[str] = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_fast_model: Optional[str] = None  # Optional cheaper/faster model for summarization

    # OpenRouter-specific configuration
    openrouter_api_key: Optional[str] = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openai/gpt-4o-mini"
    openrouter_fallback_models: str = ""  # Comma-separated fallback models
    openrouter_site_url: Optional[str] = "http://localhost:5173"
    openrouter_app_name: str = "AI Incident Root Cause Investigator"

    # ── Database ─────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./data/incident_investigator.db"

    # ── ChromaDB ─────────────────────────────────────────────────────────
    chroma_persist_dir: str = "./data/chroma"

    # ── Embeddings (local) ───────────────────────────────────────────────
    embedding_model: str = "all-MiniLM-L6-v2"

    # ── Analysis Controls ────────────────────────────────────────────────
    max_token_budget: int = 8_000
    llm_timeout_seconds: int = 30
    rag_top_k: int = 5
    log_chunk_size: int = 1_000

    # ── Server ───────────────────────────────────────────────────────────
    host: str = "0.0.0.0"
    port: int = 8_000
    log_level: str = "info"

    # ── Security ─────────────────────────────────────────────────────────
    api_key: Optional[str] = None
    webhook_secret: Optional[str] = None
    cors_origins: str = "http://localhost:5173"
    rate_limit_per_minute: int = 60

    # ── External Connectors (for autonomous log/commit ingestion) ────────
    elasticsearch_url: Optional[str] = None
    elasticsearch_token: Optional[str] = None
    elasticsearch_index: str = "logs-*"
    loki_url: Optional[str] = None
    loki_token: Optional[str] = None
    loki_default_query: str = '{job=~".+"} |~ "(?i)(error|fatal|critical|panic)"'
    github_token: Optional[str] = None
    github_repos: Optional[str] = None  # Comma-separated: "org/repo1,org/repo2"
    github_repo_services: Optional[str] = None  # JSON map: {"org/repo": ["auth-service"]}
    service_dependencies: Optional[str] = None  # JSON map: {"api-gateway": ["auth-service"]}
    slack_webhook_url: Optional[str] = None
    connector_lookback_minutes: int = 30  # Time window around incidents

    # ── Derived ──────────────────────────────────────────────────────────
    @property
    def is_openrouter(self) -> bool:
        """True when OpenRouter should be used as the active LLM provider."""
        provider = (self.llm_provider or "auto").lower().strip()
        if provider == "openrouter":
            return True
        if provider in ("openai", "deepseek", "custom"):
            return False
        if "openrouter.ai" in (self.llm_base_url or "").lower():
            return True
        return bool(self.openrouter_api_key and not self.llm_api_key)

    @property
    def effective_llm_api_key(self) -> Optional[str]:
        """Resolve active API key across OpenRouter and generic LLM settings."""
        if self.is_openrouter:
            return self.openrouter_api_key or self.llm_api_key
        return self.llm_api_key or self.openrouter_api_key

    @property
    def effective_llm_base_url(self) -> str:
        """Resolve active OpenAI-compatible base URL."""
        if self.is_openrouter:
            if "openrouter.ai" in (self.llm_base_url or "").lower():
                return self.llm_base_url
            return self.openrouter_base_url
        return self.llm_base_url

    @property
    def effective_llm_model(self) -> str:
        """Resolve active model name, defaulting appropriately for OpenRouter."""
        if self.is_openrouter:
            if self.llm_model != "gpt-4o-mini":
                return self.llm_model
            return self.openrouter_model
        return self.llm_model

    @property
    def effective_llm_fast_model(self) -> str:
        """Model used for lighter tasks like postmortem summarization."""
        if self.llm_fast_model:
            return self.llm_fast_model
        return self.effective_llm_model

    @property
    def effective_llm_fallback_models(self) -> list[str]:
        """Ordered list of fallback models when the primary model fails."""
        if not self.openrouter_fallback_models:
            return []
        primary = self.effective_llm_model
        return [
            m.strip()
            for m in self.openrouter_fallback_models.split(",")
            if m.strip() and m.strip() != primary
        ]

    @property
    def effective_llm_provider(self) -> str:
        """Human-readable active provider name."""
        if self.is_openrouter:
            return "openrouter"
        url = (self.effective_llm_base_url or "").lower()
        if "deepseek" in url:
            return "deepseek"
        if "openai.com" in url:
            return "openai"
        return self.llm_provider if self.llm_provider != "auto" else "custom"

    @property
    def llm_available(self) -> bool:
        """True when an LLM API key has been configured."""
        return bool(self.effective_llm_api_key)

    @property
    def data_dir(self) -> Path:
        """Ensure the data directory exists and return its path."""
        path = Path("./data")
        path.mkdir(parents=True, exist_ok=True)
        return path


settings = Settings()
