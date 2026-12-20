"""
LLM client — async OpenAI-compatible client (OpenAI, OpenRouter, DeepSeek, etc.)
with retry, timeout, OpenRouter fallback model chain, native tool calling,
token usage tracking, and graceful degradation.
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


def _record_metrics(prompt_tokens: int, completion_tokens: int, token_budget: Any) -> None:
    if token_budget is not None and (prompt_tokens or completion_tokens):
        token_budget.record_usage(prompt_tokens, completion_tokens)
    try:
        from middleware.metrics import metrics_registry
        metrics_registry.record_llm_tokens(prompt_tokens, completion_tokens)
    except Exception:
        pass


class LLMClient:
    """
    OpenAI-compatible LLM client supporting OpenAI, OpenRouter, DeepSeek, and custom endpoints.
    Supports fallback model routing, native tool calling, retries with exponential backoff,
    token tracking, JSON fallback, and graceful degradation when unavailable.
    """

    def __init__(self) -> None:
        self.last_usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0}
        self.last_model_used: Optional[str] = None

    def _candidate_models(self, model_override: Optional[str] = None) -> list[str]:
        primary = model_override or settings.effective_llm_model
        fallbacks = [
            m for m in settings.effective_llm_fallback_models
            if m != primary
        ]
        return [primary, *fallbacks]

    async def complete(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.3,
        max_tokens: int = 2000,
        json_mode: bool = False,
        token_budget: Any = None,
        model_override: Optional[str] = None,
    ) -> Optional[str]:
        """
        Send a completion request across primary + fallback models.
        Returns response text or None on failure (graceful degradation).
        """
        if not settings.llm_available:
            logger.info("llm_unavailable", reason="no_api_key")
            return None

        for model in self._candidate_models(model_override):
            try:
                return await self._call_with_retry(
                    messages, temperature, max_tokens, json_mode, token_budget, model
                )
            except Exception as e:
                if json_mode and "response_format" in str(e).lower():
                    logger.warning("llm_json_mode_unsupported_retrying_plain", model=model)
                    try:
                        return await self._call_with_retry(
                            messages, temperature, max_tokens, False, token_budget, model
                        )
                    except Exception as fallback_err:
                        logger.warning("llm_model_failed_trying_fallback", model=model, error=str(fallback_err))
                        continue
                logger.warning(
                    "llm_model_failed_trying_fallback",
                    provider=settings.effective_llm_provider,
                    model=model,
                    error=str(e),
                )
                continue

        logger.error("llm_all_models_failed", provider=settings.effective_llm_provider)
        return None

    async def complete_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float = 0.2,
        max_tokens: int = 2000,
        token_budget: Any = None,
        model_override: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """
        Invoke chat completions using native OpenAI tool/function calling.
        Returns {"content": str, "tool_calls": list[dict]} or None if unsupported/failed.
        """
        if not settings.llm_available:
            return None

        for model in self._candidate_models(model_override):
            try:
                client = _get_client()
                response = await client.chat.completions.create(
                    model=model,
                    messages=messages,
                    tools=tools,
                    tool_choice="auto",
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                choice = response.choices[0].message
                prompt_tokens = response.usage.prompt_tokens if response.usage else 0
                completion_tokens = response.usage.completion_tokens if response.usage else 0
                self.last_usage = {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                }
                self.last_model_used = model
                _record_metrics(prompt_tokens, completion_tokens, token_budget)

                tool_calls = []
                if choice.tool_calls:
                    for tc in choice.tool_calls:
                        tool_calls.append({
                            "id": tc.id,
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        })
                return {"content": choice.content or "", "tool_calls": tool_calls}
            except Exception as e:
                logger.warning("llm_tool_call_failed", model=model, error=str(e))
                continue
        return None

    async def _call_with_retry(
        self,
        messages: list[dict[str, Any]],
        temperature: float,
        max_tokens: int,
        json_mode: bool,
        token_budget: Any = None,
        model: Optional[str] = None,
    ) -> str:
        active_model = model or settings.effective_llm_model
        retryer = retry(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=10),
            retry=retry_if_exception_type(_retryable_exceptions()),
            reraise=True,
        )

        @retryer
        async def _invoke() -> str:
            client = _get_client()

            kwargs: dict[str, Any] = {
                "model": active_model,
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
            self.last_model_used = active_model
            _record_metrics(prompt_tokens, completion_tokens, token_budget)

            logger.info(
                "llm_call_success",
                provider=settings.effective_llm_provider,
                model=active_model,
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
        model_override: Optional[str] = None,
    ) -> Optional[dict]:
        """Complete and parse as JSON. Returns None on failure."""
        content = await self.complete(
            messages,
            temperature,
            max_tokens,
            json_mode=True,
            token_budget=token_budget,
            model_override=model_override,
        )
        return self.parse_json_content(content)

    @staticmethod
    def parse_json_content(content: Optional[str]) -> Optional[dict]:
        """Extract and parse JSON from raw or markdown-fenced LLM output."""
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
