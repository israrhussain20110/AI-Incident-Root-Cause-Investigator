"""
Log Connector — pulls logs from Elasticsearch or Grafana Loki APIs.
Used to auto-enrich incidents with relevant logs from production systems.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
import structlog

from config import settings

logger = structlog.get_logger()

# Reusable timeout for external HTTP calls
_TIMEOUT = httpx.Timeout(15.0, connect=5.0)


class LogConnector:
    """
    Pulls logs from Elasticsearch or Loki within a time window around an incident.
    Supports both adapters; uses whichever is configured.
    """

    async def fetch_logs(
        self,
        incident_time: datetime,
        lookback_minutes: Optional[int] = None,
        query_filter: Optional[str] = None,
        max_results: int = 200,
    ) -> list[str]:
        """
        Fetch log lines from the configured backend.
        Returns raw log strings ready for ingestion.
        """
        window = lookback_minutes or settings.connector_lookback_minutes

        if settings.elasticsearch_url:
            return await self._fetch_from_elasticsearch(
                incident_time, window, query_filter, max_results
            )
        elif settings.loki_url:
            return await self._fetch_from_loki(
                incident_time, window, query_filter, max_results
            )
        else:
            logger.info("log_connector_no_backend_configured")
            return []

    @property
    def is_configured(self) -> bool:
        return bool(settings.elasticsearch_url or settings.loki_url)

    # ── Elasticsearch Adapter ────────────────────────────────────────────

    async def _fetch_from_elasticsearch(
        self,
        incident_time: datetime,
        lookback_minutes: int,
        query_filter: Optional[str],
        max_results: int,
    ) -> list[str]:
        """Query Elasticsearch _search API for logs in the incident window."""
        start = incident_time - timedelta(minutes=lookback_minutes)
        end = incident_time + timedelta(minutes=10)

        # Build ES query
        must_clauses: list[dict] = [
            {
                "range": {
                    "@timestamp": {
                        "gte": start.isoformat(),
                        "lte": end.isoformat(),
                    }
                }
            }
        ]

        if query_filter:
            must_clauses.append({"query_string": {"query": query_filter}})

        body = {
            "size": max_results,
            "sort": [{"@timestamp": "asc"}],
            "query": {"bool": {"must": must_clauses}},
        }

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if settings.elasticsearch_token:
            headers["Authorization"] = f"Bearer {settings.elasticsearch_token}"

        url = f"{settings.elasticsearch_url.rstrip('/')}/{settings.elasticsearch_index}/_search"

        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                resp = await client.post(url, json=body, headers=headers)
                resp.raise_for_status()
                data = resp.json()

            hits = data.get("hits", {}).get("hits", [])
            lines: list[str] = []
            for hit in hits:
                src = hit.get("_source", {})
                ts = src.get("@timestamp", "")
                level = src.get("level", src.get("log.level", ""))
                message = src.get("message", src.get("log", str(src)))
                source = src.get("service.name", src.get("host.name", ""))
                lines.append(f"[{ts}] {level.upper()} [{source}] {message}")

            logger.info(
                "elasticsearch_logs_fetched",
                count=len(lines),
                window_start=start.isoformat(),
            )
            return lines

        except Exception as e:
            logger.error("elasticsearch_fetch_failed", error=str(e))
            return []

    # ── Loki (Grafana) Adapter ───────────────────────────────────────────

    async def _fetch_from_loki(
        self,
        incident_time: datetime,
        lookback_minutes: int,
        query_filter: Optional[str],
        max_results: int,
    ) -> list[str]:
        """Query Grafana Loki query_range API for logs in the incident window."""
        start = incident_time - timedelta(minutes=lookback_minutes)
        end = incident_time + timedelta(minutes=10)

        # Convert to nanosecond Unix timestamps (Loki format)
        start_ns = int(start.timestamp() * 1e9)
        end_ns = int(end.timestamp() * 1e9)

        # Default LogQL query or use provided filter
        logql = query_filter or '{job=~".+"} |~ "(?i)(error|fatal|critical|panic)"'

        params = {
            "query": logql,
            "start": str(start_ns),
            "end": str(end_ns),
            "limit": str(max_results),
            "direction": "forward",
        }

        headers: dict[str, str] = {}
        if settings.loki_token:
            headers["Authorization"] = f"Bearer {settings.loki_token}"

        url = f"{settings.loki_url.rstrip('/')}/loki/api/v1/query_range"

        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                resp = await client.get(url, params=params, headers=headers)
                resp.raise_for_status()
                data = resp.json()

            lines: list[str] = []
            for stream in data.get("data", {}).get("result", []):
                stream_labels = stream.get("stream", {})
                source = stream_labels.get("job", stream_labels.get("app", ""))
                for ts_ns, line in stream.get("values", []):
                    ts = datetime.fromtimestamp(
                        int(ts_ns) / 1e9, tz=timezone.utc
                    ).strftime("%Y-%m-%dT%H:%M:%S")
                    lines.append(f"[{ts}] [{source}] {line}")

            logger.info(
                "loki_logs_fetched",
                count=len(lines),
                window_start=start.isoformat(),
            )
            return lines

        except Exception as e:
            logger.error("loki_fetch_failed", error=str(e))
            return []
