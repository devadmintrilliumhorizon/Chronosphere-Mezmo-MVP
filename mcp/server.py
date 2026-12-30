#!/usr/bin/env python3
"""Read only MCP server for the log pipeline demo.

It reads the local log file written by app/log-generator.py and the Fluent Bit and OpenTelemetry
collector config files in this repo. No network, no writes. Run it with: python3 mcp/server.py (stdio).
"""
from __future__ import annotations

import os
import re
from collections import Counter, deque
from pathlib import Path

import yaml
from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

REPO = Path(__file__).resolve().parent.parent
LINE = re.compile(r"^(\S+ \S+) ([A-Z]+) (.*)$")
SECRET_KEY = re.compile(r"(?i)token|secret|passw|api_?key|authorization|credential|^auth|headers?$")
MAX_TAIL = 500
MAX_MATCHES = 200
MAX_LINE = 2_000
MAX_SCAN_BYTES = 20_000_000
READ_ONLY = ToolAnnotations(read_only_hint=True)

server = MCPServer(
    "chronosphere-mezmo-mvp",
    instructions=(
        "Read only view of the log pipeline demo: tail, summarise and search the local log file, "
        "and describe the Fluent Bit and OpenTelemetry collector stages from their config files."
    ),
)


def log_path() -> Path:
    """LOG_FILE if set (relative paths are relative to the repo), else logs/app.log in the repo."""
    path = Path(os.environ.get("LOG_FILE") or "logs/app.log")
    return path if path.is_absolute() else REPO / path


def config_dir() -> Path:
    return Path(os.environ.get("PIPELINE_CONFIG_DIR") or REPO)


def _lines():
    """Yield log lines, reading at most the last 20 MB so a long running demo stays fast."""
    path = log_path()
    if not path.is_file():
        raise FileNotFoundError(f"no log file at {path.name}; run app/log-generator.py or set LOG_FILE")
    with open(path, "rb") as handle:
        size = path.stat().st_size
        if size > MAX_SCAN_BYTES:
            handle.seek(size - MAX_SCAN_BYTES)
            handle.readline()  # skip the partial first line
        for raw in handle:
            yield raw.decode("utf-8", errors="replace").rstrip("\n")[:MAX_LINE]


def _safe(func):
    """Turn a missing log file into a readable error instead of a stack trace."""
    try:
        return func()
    except FileNotFoundError as exc:
        return {"error": str(exc)}


@server.tool(annotations=READ_ONLY)
def tail_logs(lines: int = 50) -> dict:
    """Return the last N lines of the log file (default 50, at most 500), oldest first."""
    count = max(1, min(int(lines), MAX_TAIL))
    return _safe(lambda: {"lines": list(deque(_lines(), maxlen=count))})


@server.tool(annotations=READ_ONLY)
def log_summary() -> dict:
    """Count log lines by level (INFO, ERROR and so on) and by event name, the first word of the
    message. Also returns the total, lines that did not parse, and the first and last timestamps."""
    def summarise() -> dict:
        levels, events = Counter(), Counter()
        total = unparsed = 0
        first = last = ""
        for line in _lines():
            total += 1
            match = LINE.match(line)
            if not match:
                unparsed += 1
                continue
            stamp, level, message = match.groups()
            first = first or stamp
            last = stamp
            levels[level] += 1
            events[message.split(" ", 1)[0]] += 1
        return {"total": total, "by_level": dict(levels.most_common()), "by_event": dict(events.most_common()),
                "unparsed": unparsed, "first_time": first, "last_time": last}
    return _safe(summarise)


@server.tool(annotations=READ_ONLY)
def search_logs(query: str, limit: int = 50) -> dict:
    """Return the most recent log lines containing the text (not case sensitive), oldest first,
    at most 200, with a count of all matches."""
    query = str(query).strip()
    if not 1 <= len(query) <= 200:
        return {"error": "query must be 1 to 200 characters"}
    count = max(1, min(int(limit), MAX_MATCHES))
    needle = query.lower()

    def search() -> dict:
        found = [line for line in _lines() if needle in line.lower()]
        return {"matches": found[-count:], "total_matches": len(found), "capped": len(found) > count}
    return _safe(search)


def _redact(value):
    if isinstance(value, dict):
        return {k: "[redacted]" if SECRET_KEY.search(str(k)) else _redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


def _fluent_bit_sections(path: Path) -> list[dict]:
    sections: list[dict] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "@")):
            continue
        if line.startswith("[") and line.endswith("]"):
            sections.append({"section": line[1:-1].upper(), "settings": {}})
        elif sections:
            key, _, value = line.partition(" ")
            sections[-1]["settings"].setdefault(key, []).append(value.strip())
    for section in sections:
        settings = {k: v[0] if len(v) == 1 else v for k, v in section["settings"].items()}
        section["settings"] = _redact(settings)
    return sections


def _find(*names: str) -> Path | None:
    return next((config_dir() / n for n in names if (config_dir() / n).is_file()), None)


@server.tool(annotations=READ_ONLY)
def describe_pipeline() -> dict:
    """Describe the pipeline stages from the config files that exist: Fluent Bit inputs, filters and
    outputs, its parsers, and the collector's receivers, processors, exporters and pipelines. Values
    under keys that look like secrets are redacted. Lists any config file that is missing."""
    stages, missing, details = [], [], {}
    fluent = _find("Fluentbit/fluent-bit.conf", "fluentbit/fluent-bit.conf", "fluent-bit/fluent-bit.conf")
    if fluent:
        sections = _fluent_bit_sections(fluent)
        details["fluent_bit"] = {"file": fluent.relative_to(config_dir()).as_posix(), "sections": sections}
        for s in sections:
            if s["section"] in ("INPUT", "FILTER", "OUTPUT"):
                stages.append(f"Fluent Bit {s['section'].lower()}: {s['settings'].get('Name', '?')}")
    else:
        missing.append("fluent-bit.conf")
    parsers = _find("Fluentbit/parsers.conf", "fluentbit/parsers.conf", "fluent-bit/parsers.conf")
    if parsers:
        details["fluent_bit_parsers"] = [s["settings"] for s in _fluent_bit_sections(parsers)]
    collector = _find("otel-collector/otel-collector.yaml", "otel-collector/otel-collector.yml")
    if collector:
        try:
            config = yaml.safe_load(collector.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            config = None
        if not isinstance(config, dict):
            return {"error": f"{collector.name} is not a valid collector config"}
        pipelines = (config.get("service") or {}).get("pipelines") or {}
        details["otel_collector"] = _redact({k: config.get(k) for k in ("receivers", "processors", "exporters")}
                                            | {"pipelines": pipelines,
                                               "file": collector.relative_to(config_dir()).as_posix()})
        for name, pipe in pipelines.items():
            for kind in ("receivers", "processors", "exporters"):
                for item in (pipe or {}).get(kind) or []:
                    stages.append(f"Collector {name} {kind[:-1]}: {item}")
    else:
        missing.append("otel-collector.yaml")
    return {"stages": stages, "details": details, "missing": missing}


if __name__ == "__main__":
    server.run()
