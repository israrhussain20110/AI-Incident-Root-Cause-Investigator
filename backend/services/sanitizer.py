"""
Sanitizer — scrubs PII/secrets before sending untrusted logs/commits to external
LLMs (OpenRouter, OpenAI, DeepSeek) and wraps untrusted data in XML delimiters
to defend against prompt injection.
"""

from __future__ import annotations

import re

# Ordered high-specificity patterns first
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # JWT tokens
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
    # Bearer / Basic auth headers
    (re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 [REDACTED_TOKEN]"),
    # Provider API keys (OpenAI, OpenRouter, GitHub, Slack, AWS)
    (re.compile(r"\bsk-(?:or-v1-|proj-)?[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED_SLACK_TOKEN]"),
    # Key=value credentials
    (
        re.compile(r"(?i)(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)(\s*[:=]\s*['\"]?)([^\s'\",;&]+)"),
        r"\1\2[REDACTED]",
    ),
    # Email addresses (skip commit author domain? Mask user part while preserving context)
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    # Credit-card-like 13-16 digit sequences
    (re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"), "[REDACTED_NUMBER]"),
]


def redact_secrets(text: str) -> str:
    """Redact common API keys, tokens, credentials, and PII from text."""
    if not text:
        return text
    sanitized = text
    for pattern, replacement in _SECRET_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def wrap_untrusted(label: str, content: str) -> str:
    """
    Wrap untrusted external content (logs, commits, alerts) in XML delimiters
    so the LLM treats it strictly as data, preventing prompt injection.
    """
    safe_tag = re.sub(r"[^a-z0-9_]", "_", label.lower())
    tag = f"untrusted_{safe_tag}"
    cleaned = redact_secrets(content)
    # Neutralize any embedded closing tag attempt
    cleaned = cleaned.replace(f"</{tag}>", f"&lt;/{tag}&gt;")
    return f"<{tag}>\n{cleaned}\n</{tag}>"
