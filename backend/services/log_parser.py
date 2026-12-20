"""
Log Semantic Parser — transforms raw log lines into structured events.
Handles syslog, JSON, nginx, and generic formats via regex.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Optional

import structlog

logger = structlog.get_logger()

# ── Regex patterns for common log formats ────────────────────────────────

# Syslog: "Mar  4 12:05:23 hostname service[pid]: message"
SYSLOG_PATTERN = re.compile(
    r"^(?P<timestamp>\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})\s+"
    r"(?P<source>\S+)\s+"
    r"(?P<service>\S+?)(?:\[(?P<pid>\d+)\])?:\s+"
    r"(?P<message>.+)$"
)

# ISO timestamp with level: "2024-01-15T10:30:45.123Z ERROR [service] message"
ISO_LEVEL_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\s+"
    r"(?P<level>DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL|CRITICAL)\s+"
    r"(?:\[(?P<source>[^\]]+)\]\s+)?"
    r"(?P<message>.+)$"
)

# Nginx access log: '127.0.0.1 - - [15/Jan/2024:10:30:45 +0000] "GET /api 200"'
NGINX_PATTERN = re.compile(
    r'^(?P<ip>\S+)\s+\S+\s+\S+\s+'
    r'\[(?P<timestamp>[^\]]+)\]\s+'
    r'"(?P<method>\w+)\s+(?P<path>\S+)\s+\S+"\s+'
    r'(?P<status>\d{3})\s+'
    r'(?P<bytes>\d+)'
)

# Generic: any line with a recognizable level keyword
GENERIC_LEVEL_PATTERN = re.compile(
    r"(?P<level>DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL|CRITICAL)",
    re.IGNORECASE,
)

# Timestamp extraction fallback
TIMESTAMP_PATTERNS = [
    # ISO 8601
    re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"),
    # Common log date
    re.compile(r"\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2}\s+[+-]\d{4}"),
    # Syslog date
    re.compile(r"\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}"),
]

LEVEL_PRIORITY = {
    "FATAL": 5, "CRITICAL": 5, "ERROR": 4, "WARN": 3,
    "WARNING": 3, "INFO": 2, "DEBUG": 1,
}


def _parse_timestamp(ts_str: str) -> Optional[datetime]:
    """Best-effort timestamp parsing returning timezone-aware UTC datetimes."""
    if not ts_str or not isinstance(ts_str, str):
        return None
    cleaned = ts_str.strip()
    if not cleaned:
        return None

    # Try ISO 8601 directly first (handles arbitrary fractional seconds and offsets)
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        pass

    formats = [
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%d/%b/%Y:%H:%M:%S %z",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(cleaned, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue

    # Syslog timestamp without year: "Mar  4 12:05:23"
    try:
        normalized_syslog = re.sub(r"\s+", " ", cleaned)
        dt = datetime.strptime(normalized_syslog, "%b %d %H:%M:%S")
        return dt.replace(year=datetime.now(timezone.utc).year, tzinfo=timezone.utc)
    except ValueError:
        return None


class LogParser:
    """
    Multi-format log parser.
    Tries structured formats first, falls back to regex extraction.
    """

    def parse_line(self, line: str) -> dict:
        """Parse a single log line → structured dict."""
        line = line.strip()
        if not line:
            return {"message": "", "level": None, "timestamp": None, "source": None}

        # Try JSON first
        if line.startswith("{"):
            result = self._parse_json(line)
            if result:
                return result

        # Try known formats
        for parser in [self._parse_iso_level, self._parse_syslog, self._parse_nginx]:
            result = parser(line)
            if result:
                return result

        # Fallback: extract what we can
        return self._parse_generic(line)

    def parse_batch(self, lines: list[str]) -> list[dict]:
        """Parse a batch of log lines (grouping multiline stack traces first)."""
        grouped = self.group_multiline_logs(lines)
        return [self.parse_line(line) for line in grouped if line.strip()]

    @staticmethod
    def group_multiline_logs(lines: list[str]) -> list[str]:
        """
        Merge multiline stack traces (Python tracebacks, Java/Node stack frames,
        indented continuation lines, and final Python exception lines) onto their
        preceding log entry.
        """
        continuation_re = re.compile(
            r"^(?:\s+|at\s+\S+\(|Caused by:|Traceback \(most recent call last\):|\.\.\.\s+\d+\s+more)"
        )
        py_exc_re = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Exit|Interrupt|Failure):")
        grouped: list[str] = []
        in_traceback = False
        for raw in lines:
            if not raw.strip():
                in_traceback = False
                continue
            if grouped and (
                continuation_re.match(raw)
                or (in_traceback and py_exc_re.match(raw))
            ):
                grouped[-1] = f"{grouped[-1]}\n{raw.rstrip()}"
                if "Traceback (most recent call last):" in raw or raw.lstrip().startswith('File "'):
                    in_traceback = True
                elif py_exc_re.match(raw):
                    in_traceback = False
            else:
                grouped.append(raw.rstrip())
                in_traceback = "Traceback (most recent call last):" in raw
        return grouped

    def _parse_json(self, line: str) -> Optional[dict]:
        try:
            data = json.loads(line)
            return {
                "timestamp": _parse_timestamp(
                    data.get("timestamp", data.get("time", data.get("@timestamp", "")))
                ),
                "level": self._normalize_level(
                    data.get("level", data.get("severity", data.get("log_level", "")))
                ),
                "source": data.get("source", data.get("logger", data.get("service", None))),
                "message": data.get("message", data.get("msg", json.dumps(data))),
            }
        except (json.JSONDecodeError, AttributeError):
            return None

    def _parse_iso_level(self, line: str) -> Optional[dict]:
        match = ISO_LEVEL_PATTERN.match(line)
        if not match:
            return None
        return {
            "timestamp": _parse_timestamp(match.group("timestamp")),
            "level": self._normalize_level(match.group("level")),
            "source": match.group("source"),
            "message": match.group("message"),
        }

    def _parse_syslog(self, line: str) -> Optional[dict]:
        match = SYSLOG_PATTERN.match(line)
        if not match:
            return None
        return {
            "timestamp": _parse_timestamp(match.group("timestamp")),
            "level": None,  # syslog doesn't always have level
            "source": match.group("service"),
            "message": match.group("message"),
        }

    def _parse_nginx(self, line: str) -> Optional[dict]:
        match = NGINX_PATTERN.match(line)
        if not match:
            return None
        status = int(match.group("status"))
        level = "ERROR" if status >= 500 else "WARN" if status >= 400 else "INFO"
        return {
            "timestamp": _parse_timestamp(match.group("timestamp")),
            "level": level,
            "source": "nginx",
            "message": f"{match.group('method')} {match.group('path')} → {status}",
        }

    def _parse_generic(self, line: str) -> dict:
        """Fallback parser — extract timestamp and level via patterns."""
        level = None
        level_match = GENERIC_LEVEL_PATTERN.search(line)
        if level_match:
            level = self._normalize_level(level_match.group("level"))

        timestamp = None
        for pattern in TIMESTAMP_PATTERNS:
            ts_match = pattern.search(line)
            if ts_match:
                timestamp = _parse_timestamp(ts_match.group())
                break

        return {
            "timestamp": timestamp,
            "level": level,
            "source": None,
            "message": line,
        }

    @staticmethod
    def _normalize_level(level: str | None) -> str | None:
        if not level:
            return None
        level = level.upper().strip()
        if level == "WARNING":
            level = "WARN"
        return level if level in LEVEL_PRIORITY else None
