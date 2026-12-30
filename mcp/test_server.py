"""Tests for the log pipeline MCP server. No network. Logs and configs are written to temp folders."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

import server

LOG = """2026-12-30 08:00:00,001 INFO user_signup_success user_id=1234 region=us-east
2026-12-30 08:00:02,002 INFO user_login_failed user_id=5678 region=eu-west reason=invalid_password
2026-12-30 08:00:04,003 ERROR error_processing_payment user_id=4321 error_code=402
2026-12-30 08:00:06,004 INFO health_check passed status=200
not a log line
2026-12-30 08:00:08,005 INFO user_signup_success user_id=1234 region=us-east
"""


def call(name: str, args: dict | None = None) -> dict:
    result = asyncio.run(server.server.call_tool(name, args or {}))
    return json.loads(result.content[0].text)


@pytest.fixture()
def log_file(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "app.log"
    path.write_text(LOG)
    monkeypatch.setenv("LOG_FILE", str(path))
    return path


def test_every_tool_is_listed_and_read_only():
    tools = asyncio.run(server.server.list_tools())
    assert {t.name for t in tools} == {"tail_logs", "log_summary", "search_logs", "describe_pipeline"}
    assert all(t.annotations and t.annotations.read_only_hint for t in tools)


def test_log_file_defaults_to_the_repo_and_relative_paths_are_repo_relative(monkeypatch):
    monkeypatch.delenv("LOG_FILE", raising=False)
    assert server.log_path() == server.REPO / "logs" / "app.log"
    monkeypatch.setenv("LOG_FILE", "other/x.log")
    assert server.log_path() == server.REPO / "other" / "x.log"


def test_tail_logs_returns_last_lines_and_caps(log_file):
    out = call("tail_logs", {"lines": 2})
    assert out["lines"] == LOG.splitlines()[-2:]
    assert len(call("tail_logs", {"lines": 10_000})["lines"]) == 6


def test_log_summary_counts_levels_and_events(log_file):
    out = call("log_summary")
    assert out["total"] == 6 and out["unparsed"] == 1
    assert out["by_level"] == {"INFO": 4, "ERROR": 1}
    assert out["by_event"]["user_signup_success"] == 2
    assert out["by_event"]["error_processing_payment"] == 1
    assert out["first_time"] == "2026-12-30 08:00:00,001"
    assert out["last_time"] == "2026-12-30 08:00:08,005"


def test_search_logs_is_case_insensitive_and_capped(log_file):
    out = call("search_logs", {"query": "USER_ID=1234"})
    assert out["total_matches"] == 2 and out["capped"] is False
    capped = call("search_logs", {"query": "user", "limit": 1})
    assert capped["matches"] == [LOG.splitlines()[-1]] and capped["capped"] is True
    assert "error" in call("search_logs", {"query": "   "})


def test_missing_log_file_is_a_readable_error(tmp_path, monkeypatch):
    monkeypatch.setenv("LOG_FILE", str(tmp_path / "nope.log"))
    for name, args in (("tail_logs", {}), ("log_summary", {}), ("search_logs", {"query": "x"})):
        out = call(name, args)
        assert "no log file" in out["error"] and "Traceback" not in out["error"]


def test_large_log_files_only_scan_the_tail(log_file, monkeypatch):
    monkeypatch.setattr(server, "MAX_SCAN_BYTES", 100)
    lines = call("tail_logs", {"lines": 500})["lines"]
    assert lines and lines[-1] == LOG.splitlines()[-1] and len(lines) < 6


def test_describe_pipeline_reads_the_repo_configs(monkeypatch):
    monkeypatch.delenv("PIPELINE_CONFIG_DIR", raising=False)
    out = call("describe_pipeline")
    assert out["missing"] == []
    assert "Fluent Bit input: tail" in out["stages"]
    assert "Fluent Bit output: forward" in out["stages"]
    assert "Collector logs receiver: fluentforward" in out["stages"]
    assert "Collector logs exporter: debug" in out["stages"]
    assert out["details"]["fluent_bit_parsers"][0]["Name"] == "app_parser"


def test_describe_pipeline_redacts_secrets_and_lists_missing(tmp_path, monkeypatch):
    (tmp_path / "otel-collector").mkdir()
    (tmp_path / "otel-collector" / "otel-collector.yaml").write_text(
        "receivers:\n  otlp: {}\nexporters:\n  otlphttp/chronosphere:\n    endpoint: https://example.invalid\n"
        "    headers:\n      API-Token: super-secret-value\n"
        "service:\n  pipelines:\n    logs:\n      receivers: [otlp]\n      exporters: [otlphttp/chronosphere]\n")
    monkeypatch.setenv("PIPELINE_CONFIG_DIR", str(tmp_path))
    out = call("describe_pipeline")
    assert out["missing"] == ["fluent-bit.conf"]
    assert "Collector logs exporter: otlphttp/chronosphere" in out["stages"]
    assert "super-secret-value" not in json.dumps(out)


def test_describe_pipeline_reports_bad_yaml(tmp_path, monkeypatch):
    (tmp_path / "otel-collector").mkdir()
    (tmp_path / "otel-collector" / "otel-collector.yaml").write_text("receivers: [unclosed\n")
    monkeypatch.setenv("PIPELINE_CONFIG_DIR", str(tmp_path))
    assert "error" in call("describe_pipeline")
