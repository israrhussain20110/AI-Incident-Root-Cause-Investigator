"""
Notification service — optional Slack webhook notifications for auto-created
incidents and completed root cause analyses.
"""

from __future__ import annotations

import httpx
import structlog

from config import settings

logger = structlog.get_logger()


async def send_slack_notification(
    title: str,
    summary: str,
    severity: str = "P2",
    top_hypothesis: str | None = None,
) -> bool:
    """Post a formatted alert/analysis message to Slack if SLACK_WEBHOOK_URL is set."""
    if not settings.slack_webhook_url:
        return False

    emoji = "🚨" if severity == "P1" else ("⚠️" if severity == "P2" else "ℹ️")
    lines = [f"{emoji} *[{severity}] {title}*", summary]
    if top_hypothesis:
        lines.append(f"*Top Hypothesis:* {top_hypothesis}")

    payload = {"text": "\n".join(lines)}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(settings.slack_webhook_url, json=payload)
            resp.raise_for_status()
        logger.info("slack_notification_sent", title=title, severity=severity)
        return True
    except Exception as e:
        logger.warning("slack_notification_failed", error=str(e))
        return False
