"""
LLM client — async OpenAI-compatible client (OpenAI, OpenRouter, DeepSeek, etc.)
with retry, timeout, token usage tracking, and graceful degradation.
"""

from __future__ import annotations

import json
from typing import Any, Optional

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from config import settings

logger = structlog.get_logger()

# Cached client keyed by (api_key, base_url, timeout, headers_tuple)
_client = None
_client_cache_key: Optional[tuple] = None


def _build_default_headers() -> dict[str, str]:
    """Build provider-specific headers (e.g. OpenRouter attribution headers)."""
    headers: dict[str, str] = {}
    if settings.is_openrouter:
        if settings.openrouter_site_url:
            headers["HTTP-Referer"] = settings.openrouter_site_url
        if settings.openrouter_app_name:
            headers["X-Title"] = settings.openrouter_app_name
    return headers


def _get_client():
    """Lazy-init (and refresh on config change) the AsyncOpenAI client."""
    global _client, _client_cache_key
    api_key = settings.effective_llm_api_key or "dummy"
    base_url = settings.effective_llm_base_url
    headers = _build_default_headers()
    cache_key = (
        api_key,
        base_url,
        settings.llm_timeout_seconds,
        tuple(sorted(headers.items())),
    )

    if _client is None or _client_cache_key != cache_key:
        from openai import AsyncOpenAI

        _client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=settings.llm_timeout_seconds,
            default_headers=headers or None,
        )
        _client_cache_key = cache_key

    return _client


def _retryable_exceptions() -> tuple[type[BaseException], ...]:
    """Collect transient network/rate-limit exceptions for tenacity retries."""
    excs: list[type[BaseException]] = [
        TimeoutError,
        ConnectionError,
        httpx.TimeoutException,
        httpx.NetworkError,
    ]
    try:
        from openai import (
            APIConnectionError,
            APITimeoutError,
            InternalServerError,
            RateLimitError,
        )

        excs.extend([APITimeoutError, APIConnectionError, RateLimitError, InternalServerError])
    except ImportError:
        pass
    return tuple(excs)


class LLMClient:
    """
    OpenAI-compatible LLM client supporting OpenAI, OpenRouter, DeepSeek, and custom endpoints.
    Handles retries with exponential backoff, timeouts, token usage tracking, JSON fallback,
    and graceful degradation when unavailable.
    """

    def __init__(self) -> None:
        self.last_usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0}

    async def complete(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.3,
        max_tokens: int = 2000,
        json_mode: bool = False,
        token_budget: Any = None,
    ) -> Optional[str]:
        """
        Send a completion request. Returns response text or None on failure.
        Returns None (degrades gracefully) instead of raising.
        """
        if not settings.llm_available:
            logger.info("llm_unavailable", reason="no_api_key")
            return None

        try:
            return await self._call_with_retry(
                messages, temperature, max_tokens, json_mode, token_budget
            )
        except Exception as e:
            # Some OpenRouter / third-party models reject response_format=json_object
            if json_mode and "response_format" in str(e).lower():
                logger.warning("llm_json_mode_unsupported_retrying_plain", model=settings.effective_llm_model)
                try:
                    return await self._call_with_retry(
                        messages, temperature, max_tokens, False, token_budget
                    )
                except Exception as fallback_err:
                    logger.error("llm_call_failed", error=str(fallback_err))
                    return None
            logger.error(
                "llm_call_failed",
                provider=settings.effective_llm_provider,
                model=settings.effective_llm_model,
                error=str(e),
            )
            return None

    async def _call_with_retry(
        self,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        json_mode: bool,
        token_budget: Any = None,
    ) -> str:
        retryer = retry(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=10),
            retry=retry_if_exception_type(_retryable_exceptions()),
            reraise=True,
        )

        @retryer
        async def _invoke() -> str:
            client = _get_client()
            model = settings.effective_llm_model

            kwargs: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }

            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}

            response = await client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content or ""

            prompt_tokens = response.usage.prompt_tokens if response.usage else 0
            completion_tokens = response.usage.completion_tokens if response.usage else 0
            self.last_usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            }
            if token_budget is not None and (prompt_tokens or completion_tokens):
                token_budget.record_usage(prompt_tokens, completion_tokens)

            logger.info(
                "llm_call_success",
                provider=settings.effective_llm_provider,
                model=model,
                tokens_prompt=prompt_tokens,
                tokens_completion=completion_tokens,
            )
            return content

        return await _invoke()

    async def complete_json(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.2,
        max_tokens: int = 2000,
        token_budget: Any = None,
    ) -> Optional[dict]:
        """Complete and parse as JSON. Returns None on failure."""
        content = await self.complete(
            messages,
            temperature,
            max_tokens,
            json_mode=True,
            token_budget=token_budget,
        )
        if not content:
            return None

        cleaned = content.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if len(lines) >= 3:
                cleaned = "\n".join(lines[1:-1]).strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            logger.warning("llm_json_parse_failed", content=content[:200])
            try:
                start = cleaned.index("{")
                end = cleaned.rindex("}") + 1
                return json.loads(cleaned[start:end])
            except (ValueError, json.JSONDecodeError):
                return None
