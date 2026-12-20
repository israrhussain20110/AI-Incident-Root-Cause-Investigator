"""
Lightweight Prometheus-compatible metrics registry and HTTP middleware.
No external prometheus_client dependency required.
"""

from __future__ import annotations

import threading
import time

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware


class MetricsRegistry:
    """Thread-safe in-process counters and timing summaries."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.http_requests_total: dict[tuple[str, str, int], int] = {}
        self.http_request_duration_sum: float = 0.0
        self.http_request_duration_count: int = 0
        self.analysis_runs_total: int = 0
        self.analysis_degraded_total: int = 0
        self.llm_prompt_tokens_total: int = 0
        self.llm_completion_tokens_total: int = 0

    def record_http(self, method: str, path: str, status_code: int, duration: float) -> None:
        key = (method, path, status_code)
        with self._lock:
            self.http_requests_total[key] = self.http_requests_total.get(key, 0) + 1
            self.http_request_duration_sum += duration
            self.http_request_duration_count += 1

    def record_analysis(self, degraded: bool) -> None:
        with self._lock:
            self.analysis_runs_total += 1
            if degraded:
                self.analysis_degraded_total += 1

    def record_llm_tokens(self, prompt_tokens: int, completion_tokens: int) -> None:
        with self._lock:
            self.llm_prompt_tokens_total += prompt_tokens
            self.llm_completion_tokens_total += completion_tokens

    def render_prometheus(self) -> str:
        lines: list[str] = []
        with self._lock:
            lines.append("# HELP irca_http_requests_total Total HTTP requests handled.")
            lines.append("# TYPE irca_http_requests_total counter")
            for (method, path, status), count in sorted(self.http_requests_total.items()):
                lines.append(
                    f'irca_http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}'
                )

            lines.append("# HELP irca_http_request_duration_seconds_sum Cumulative request duration.")
            lines.append("# TYPE irca_http_request_duration_seconds_sum counter")
            lines.append(f"irca_http_request_duration_seconds_sum {self.http_request_duration_sum:.6f}")

            lines.append("# HELP irca_http_request_duration_seconds_count Total timed requests.")
            lines.append("# TYPE irca_http_request_duration_seconds_count counter")
            lines.append(f"irca_http_request_duration_seconds_count {self.http_request_duration_count}")

            lines.append("# HELP irca_analysis_runs_total Total RCA analysis runs completed.")
            lines.append("# TYPE irca_analysis_runs_total counter")
            lines.append(f"irca_analysis_runs_total {self.analysis_runs_total}")

            lines.append("# HELP irca_analysis_degraded_total Total RCA runs degraded to deterministic fallback.")
            lines.append("# TYPE irca_analysis_degraded_total counter")
            lines.append(f"irca_analysis_degraded_total {self.analysis_degraded_total}")

            lines.append("# HELP irca_llm_tokens_total Cumulative LLM tokens consumed.")
            lines.append("# TYPE irca_llm_tokens_total counter")
            lines.append(f'irca_llm_tokens_total{{type="prompt"}} {self.llm_prompt_tokens_total}')
            lines.append(f'irca_llm_tokens_total{{type="completion"}} {self.llm_completion_tokens_total}')

        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()


class MetricsMiddleware(BaseHTTPMiddleware):
    """Records HTTP request count and duration per normalized path."""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path == "/metrics":
            return await call_next(request)

        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        metrics_registry.record_http(request.method, path, response.status_code, duration)
        return response
