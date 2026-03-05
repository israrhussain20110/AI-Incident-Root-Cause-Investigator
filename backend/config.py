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

    # ── LLM ──────────────────────────────────────────────────────────────
    llm_api_key: Optional[str] = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"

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
    github_token: Optional[str] = None
    github_repos: Optional[str] = None  # Comma-separated: "org/repo1,org/repo2"
    connector_lookback_minutes: int = 30  # Time window around incidents

    # ── Derived ──────────────────────────────────────────────────────────
    @property
    def llm_available(self) -> bool:
        """True when an LLM API key has been configured."""
        return bool(self.llm_api_key)

    @property
    def data_dir(self) -> Path:
        """Ensure the data directory exists and return its path."""
        path = Path("./data")
        path.mkdir(parents=True, exist_ok=True)
        return path


settings = Settings()
