"""
LLM client — async OpenAI-compatible client with retry, timeout, and
graceful degradation when the LLM is unavailable.
"""

from __future__ import annotations

import json
from typing import Any, Optional

import structlog
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from config import settings

logger = structlog.get_logger()

# Lazy-loaded client
_client = None


def _get_client():
    """Lazy-init the OpenAI client."""
    global _client
    if _client is None:
        from openai import AsyncOpenAI
        _client = AsyncOpenAI(
            api_key=settings.llm_api_key or "dummy",
            base_url=settings.llm_base_url,
            timeout=settings.llm_timeout_seconds,
        )
    return _client


class LLMClient:
    """
    OpenAI-compatible LLM client.
    Handles: retry with exponential backoff, timeout, JSON parsing,
    and graceful degradation when unavailable.
    """

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 2000,
        json_mode: bool = False,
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
                system_prompt, user_prompt, temperature, max_tokens, json_mode
            )
        except Exception as e:
            logger.error("llm_call_failed", error=str(e))
            return None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((TimeoutError, ConnectionError)),
        reraise=True,
    )
    async def _call_with_retry(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> str:
        client = _get_client()

        kwargs: dict[str, Any] = {
            "model": settings.llm_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = await client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content

        logger.info(
            "llm_call_success",
            model=settings.llm_model,
            tokens_prompt=response.usage.prompt_tokens if response.usage else 0,
            tokens_completion=response.usage.completion_tokens if response.usage else 0,
        )
        return content

    async def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 2000,
    ) -> Optional[dict]:
        """Complete and parse as JSON. Returns None on failure."""
        content = await self.complete(
            system_prompt, user_prompt, temperature, max_tokens, json_mode=True
        )
        if not content:
            return None

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            logger.warning("llm_json_parse_failed", content=content[:200])
            # Try to extract JSON from the response
            try:
                start = content.index("{")
                end = content.rindex("}") + 1
                return json.loads(content[start:end])
            except (ValueError, json.JSONDecodeError):
                return None
