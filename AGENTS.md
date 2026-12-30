# AGENTS.md

## What this is

A small observability pipeline demo: a Python log generator writes `logs/app.log`, Fluent Bit tails and parses it (standing in for a Mezmo pipeline), and forwards it to an OpenTelemetry collector, which is where Chronosphere would receive it. `docker-compose.yml` wires the three together.

## Start here

1. [README](README.md): the overview and how to run the demo.
2. [llms.txt](llms.txt): the short map of this repo for language models.
3. [MCP server](mcp/README.md): the read only tools for logs and pipeline stages.
4. Configs: [Fluent Bit](Fluentbit/fluent-bit.conf), [parsers](Fluentbit/parsers.conf) and [collector](otel-collector/otel-collector.yaml).

## Commands

```
python3 app/log-generator.py                    # writes logs/app.log every two seconds
docker-compose up --build                       # the full pipeline
pip install -r mcp/requirements.txt             # once, for the MCP server
python3 -m pytest -q mcp                        # the MCP tests (the app has no tests yet)
```

## MCP server

`mcp/server.py` exposes four read only tools: `tail_logs`, `log_summary`, `search_logs` and `describe_pipeline`. It reads the local log file (`LOG_FILE`, default `logs/app.log`) and the config files, redacts values that look like secrets, and makes no network calls. `.mcp.json` starts it for Claude Code.

## Rule: every change keeps the AI links and MCP server current

1. Any feature that adds data or an action people use adds or updates an MCP tool in the same pull request, with a test.
2. MCP tools are read only by default. A write tool needs the app's own auth, is off unless an environment flag turns it on, and never moves money, sends messages outside the company or deletes data.
3. The MCP server calls the app through its normal API or code paths, so the app's permissions apply. It never holds its own copy of secrets and never logs tokens or personal information.
4. When docs, APIs or commands move, update llms.txt and AGENTS.md in the same pull request.
