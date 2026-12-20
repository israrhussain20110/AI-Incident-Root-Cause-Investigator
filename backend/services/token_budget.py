"""
Token Budget Manager — controls context window usage and cost.
Prioritizes high-value context and truncates when needed.
"""

from __future__ import annotations

import structlog

from config import settings

logger = structlog.get_logger()

# Approximate tokens per character (conservative)
CHARS_PER_TOKEN = 4


class TokenBudgetManager:
    """
    Manages token budget for LLM calls.
    Implements prioritized truncation to keep costs bounded.
    """

    def __init__(self, max_budget: int | None = None) -> None:
        self.max_budget = max_budget or settings.max_token_budget
        self.tokens_used = 0
        self.cost_estimate = 0.0

    @property
    def remaining(self) -> int:
        return max(0, self.max_budget - self.tokens_used)

    def estimate_tokens(self, text: str) -> int:
        """Rough token estimate based on character count."""
        return len(text) // CHARS_PER_TOKEN

    def truncate_context(
        self,
        sections: list[tuple[str, str, int]],
    ) -> str:
        """
        Build context within token budget.
        Each section is (label, content, priority).
        Higher priority sections are kept first.

        Returns the combined context string.
        """
        # Sort by priority descending
        sorted_sections = sorted(sections, key=lambda s: s[2], reverse=True)

        result_parts: list[str] = []
        budget_remaining = self.max_budget - self.tokens_used

        for label, content, priority in sorted_sections:
            tokens = self.estimate_tokens(content)
            if tokens <= budget_remaining:
                result_parts.append(f"## {label}\n{content}")
                budget_remaining -= tokens
            elif budget_remaining > 100:
                # Truncate to fit
                max_chars = budget_remaining * CHARS_PER_TOKEN
                truncated = content[:max_chars] + "\n... [truncated]"
                result_parts.append(f"## {label}\n{truncated}")
                budget_remaining = 0
            else:
                result_parts.append(f"## {label}\n[omitted due to token budget]")

        context = "\n\n".join(result_parts)
        self.tokens_used += self.estimate_tokens(context)
        return context

    def record_usage(self, prompt_tokens: int, completion_tokens: int) -> None:
        """Accumulate actual token usage across LLM calls."""
        self.tokens_used += prompt_tokens + completion_tokens
        # Rough cost estimate (GPT-4o-mini baseline: $0.15/1M input, $0.60/1M output)
        self.cost_estimate += (
            (prompt_tokens * 0.15 / 1_000_000)
            + (completion_tokens * 0.60 / 1_000_000)
        )

    def get_summary(self) -> dict:
        return {
            "tokens_used": self.tokens_used,
            "budget_max": self.max_budget,
            "budget_remaining": self.remaining,
            "cost_estimate_usd": round(self.cost_estimate, 6),
        }
