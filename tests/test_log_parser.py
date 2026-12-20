"""Tests for LogParser multi-format parsing and timezone-aware timestamps."""

from __future__ import annotations

from datetime import timezone

from services.log_parser import LogParser


def test_parse_json_log():
    parser = LogParser()
    line = '{"timestamp": "2026-01-15T10:30:45.123456Z", "level": "error", "service": "auth", "message": "DB timeout"}'
    parsed = parser.parse_line(line)

    assert parsed["level"] == "ERROR"
    assert parsed["source"] == "auth"
    assert parsed["message"] == "DB timeout"
    assert parsed["timestamp"] is not None
    assert parsed["timestamp"].tzinfo == timezone.utc


def test_parse_iso_level_log():
    parser = LogParser()
    line = "2026-01-15T10:30:45Z WARNING [api-gateway] Upstream slow"
    parsed = parser.parse_line(line)

    assert parsed["level"] == "WARN"
    assert parsed["source"] == "api-gateway"
    assert parsed["message"] == "Upstream slow"
    assert parsed["timestamp"].tzinfo is not None


def test_parse_syslog_timestamp():
    parser = LogParser()
    line = "Mar  4 12:05:23 web-01 nginx[1234]: upstream connection refused"
    parsed = parser.parse_line(line)

    assert parsed["source"] == "nginx"
    assert parsed["message"] == "upstream connection refused"
    assert parsed["timestamp"] is not None
    assert parsed["timestamp"].month == 3
    assert parsed["timestamp"].day == 4
    assert parsed["timestamp"].tzinfo == timezone.utc


def test_parse_nginx_access_log():
    parser = LogParser()
    line = '10.0.0.1 - - [15/Jan/2026:10:30:45 +0000] "GET /api/orders HTTP/1.1" 502 512'
    parsed = parser.parse_line(line)

    assert parsed["level"] == "ERROR"
    assert parsed["source"] == "nginx"
    assert "502" in parsed["message"]
    assert parsed["timestamp"] is not None


def test_parse_generic_fallback():
    parser = LogParser()
    line = "2026-02-10 14:00:15 FATAL OutOfMemoryError in cache layer"
    parsed = parser.parse_line(line)

    assert parsed["level"] == "FATAL"
    assert parsed["timestamp"] is not None
    assert parsed["timestamp"].tzinfo == timezone.utc
