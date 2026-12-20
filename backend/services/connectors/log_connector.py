"""
Log Connector — pulls logs from Elasticsearch and/or Grafana Loki APIs.
Supports concurrent multi-backend querying, safe ECS field extraction, and pagination.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
import structlog

from config import settings

logger = structlog.get_logger()

_TIMEOUT = httpx.Timeout(15.0, connect=5.0)


def _extract_nested(src: dict[str, Any], dotted_key: str) -> Any:
    """Read flat dotted keys ('service.name') or nested dicts ({'service': {'name': ...}})."""
    if dotted_key in src:
        return src[dotted_key]
    current: Any = src
    for part in dotted_key.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


class LogConnector:
    """
    Pulls logs from Elasticsearch and/or Loki within a time window around an incident.
    Queries all configured backends concurrently.
    """

    async def fetch_logs(
        self,
        incident_time: datetime,
        lookback_minutes: Optional[int] = None,
        query_filter: Optional[str] = None,
        max_results: int = 200,
    ) -> list[str]:
        """Fetch log lines from all configured backends."""
        window = lookback_minutes or settings.connector_lookback_minutes
        tasks = []

        if settings.elasticsearch_url:
            tasks.append(
                self._fetch_from_elasticsearch(
                    incident_time, window, query_filter, max_results
                )
            )
        if settings.loki_url:
            tasks.append(
                self._fetch_from_loki(
                    incident_time, window, query_filter, max_results
                )
            )

        if not tasks:
            logger.info("log_connector_no_backend_configured")
            return []

        results = await asyncio.gather(*tasks, return_exceptions=True)
        merged: list[str] = []
        for res in results:
            if isinstance(res, list):
                merged.extend(res)
            elif isinstance(res, Exception):
                logger.error("log_connector_backend_failed", error=str(res))
        return merged[: max_results * len(tasks)]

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
        """Query Elasticsearch _search API with search_after pagination."""
        start = incident_time - timedelta(minutes=lookback_minutes)
        end = incident_time + timedelta(minutes=10)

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
            must_clauses.append({"simple_query_string": {"query": query_filter}})

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if settings.elasticsearch_token:
            headers["Authorization"] = f"Bearer {settings.elasticsearch_token}"

        url = f"{settings.elasticsearch_url.rstrip('/')}/{settings.elasticsearch_index}/_search"
        page_size = min(max_results, 100)
        lines: list[str] = []
        search_after: Optional[list[Any]] = None

        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                while len(lines) < max_results:
                    body: dict[str, Any] = {
                        "size": min(page_size, max_results - len(lines)),
                        "sort": [{"@timestamp": "asc"}],
                        "query": {"bool": {"must": must_clauses}},
                    }
                    if search_after is not None:
                        body["search_after"] = search_after

                    resp = await client.post(url, json=body, headers=headers)
                    resp.raise_for_status()
                    hits = resp.json().get("hits", {}).get("hits", [])
                    if not hits:
                        break

                    for hit in hits:
                        src = hit.get("_source", {}) or {}
                        ts = src.get("@timestamp", "")
                        raw_level = _extract_nested(src, "level") or _extract_nested(src, "log.level") or ""
                        level = raw_level.upper() if isinstance(raw_level, str) else str(raw_level).upper()
                        message = src.get("message", src.get("log", str(src)))
                        source = (
                            _extract_nested(src, "service.name")
                            or _extract_nested(src, "host.name")
                            or ""
                        )
                        lines.append(f"[{ts}] {level} [{source}] {message}")

                    last_sort = hits[-1].get("sort")
                    if not last_sort or len(hits) < page_size:
                        break
                    search_after = last_sort

            logger.info(
                "elasticsearch_logs_fetched",
                count=len(lines),
                window_start=start.isoformat(),
            )
            return lines
        except Exception as e:
            logger.error("elasticsearch_fetch_failed", error=str(e))
            return lines

    # ── Loki (Grafana) Adapter ───────────────────────────────────────────

    async def _fetch_from_loki(
        self,
        incident_time: datetime,
        lookback_minutes: int,
        query_filter: Optional[str],
        max_results: int,
    ) -> list[str]:
        """Query Grafana Loki query_range API with nanosecond cursor pagination."""
        start = incident_time - timedelta(minutes=lookback_minutes)
        end = incident_time + timedelta(minutes=10)

        cursor_ns = int(start.timestamp() * 1e9)
        end_ns = int(end.timestamp() * 1e9)
        logql = query_filter or settings.loki_default_query

        headers: dict[str, str] = {}
        if settings.loki_token:
            headers["Authorization"] = f"Bearer {settings.loki_token}"

        url = f"{settings.loki_url.rstrip('/')}/loki/api/v1/query_range"
        lines: list[str] = []

        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                while len(lines) < max_results and cursor_ns < end_ns:
                    batch_limit = min(max_results - len(lines), 100)
                    params = {
                        "query": logql,
                        "start": str(cursor_ns),
                        "end": str(end_ns),
                        "limit": str(batch_limit),
                        "direction": "forward",
                    }
                    resp = await client.get(url, params=params, headers=headers)
                    resp.raise_for_status()
                    streams = resp.json().get("data", {}).get("result", [])
                    if not streams:
                        break

                    batch_count = 0
                    max_ts_ns = cursor_ns
                    for stream in streams:
                        stream_labels = stream.get("stream", {}) or {}
                        source = stream_labels.get("job", stream_labels.get("app", ""))
                        for ts_ns_str, line in stream.get("values", []):
                            ts_ns_int = int(ts_ns_str)
                            max_ts_ns = max(max_ts_ns, ts_ns_int)
                            ts = datetime.fromtimestamp(
                                ts_ns_int / 1e9, tz=timezone.utc
                            ).strftime("%Y-%m-%dT%H:%M:%SZ")
                            lines.append(f"[{ts}] [{source}] {line}")
                            batch_count += 1

                    if batch_count < batch_limit or max_ts_ns <= cursor_ns:
                        break
                    cursor_ns = max_ts_ns + 1

            logger.info(
                "loki_logs_fetched",
                count=len(lines),
                window_start=start.isoformat(),
            )
            return lines
        except Exception as e:
            logger.error("loki_fetch_failed", error=str(e))
            return lines
