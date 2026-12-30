# chronosphere-mezmo-mvp MCP server

A tiny, read only MCP server for the log pipeline demo. It reads the local log file that `app/log-generator.py` writes, and the Fluent Bit and OpenTelemetry collector config files in this repo. It runs over stdio, makes no network calls and writes nothing.

## Tools

Every tool is read only (`readOnlyHint` is set) and returns JSON.

1. `tail_logs`: the last N lines of the log file, oldest first (default 50, at most 500).
2. `log_summary`: counts by level (INFO, ERROR and so on) and by event name, which is the first word of the message (for example `user_signup_success`), plus the total, lines that did not parse, and the first and last timestamps.
3. `search_logs`: the most recent lines that contain some text, not case sensitive, at most 200, with a count of all matches.
4. `describe_pipeline`: the stages read from `Fluentbit/fluent-bit.conf`, `Fluentbit/parsers.conf` and `otel-collector/otel-collector.yaml`, whichever exist: Fluent Bit inputs, filters and outputs, the parsers, and the collector's receivers, processors, exporters and pipelines. Values under keys that look like secrets (tokens, passwords, API keys, auth headers) are redacted, so a Chronosphere token added later does not leak.

The log tools read at most the last 20 MB of the file, so a long running demo stays fast. When the file does not exist they return a readable error.

## Run it

```
python3 -m venv .venv
.venv/bin/pip install -r mcp/requirements.txt
.venv/bin/python mcp/server.py          # stdio; an MCP client starts it for you
.venv/bin/python -m pytest -q mcp       # the MCP tests
```

## Environment variables

1. `LOG_FILE`: the log file to read. A relative path is relative to the repo root. Default `logs/app.log`.
2. `PIPELINE_CONFIG_DIR`: the folder that holds `Fluentbit/` and `otel-collector/`. Default the repo root. The tests use it.

## Connect Claude Code

The repo root has `.mcp.json`, so Claude Code offers to start the `chronosphere-mezmo-mvp` server when you open the repo. Accept it once. The `python3` on your path needs the packages in `mcp/requirements.txt`. Its tools show up as `mcp__chronosphere-mezmo-mvp__tail_logs` and so on.

## Tests and CI

The tests are in `mcp/test_server.py` and use temporary log and config files. `.github/workflows/mcp.yml` runs them when `mcp/`, `.mcp.json`, `llms.txt` or `AGENTS.md` change.
