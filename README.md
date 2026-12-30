# Mezmo → Fluent Bit → Chronosphere MVP

## Overview

This MVP demonstrates an observability pipeline with:
- A Python-based log generator (`app/log-generator.py`)
- A Fluent Bit configuration simulating Mezmo's pipeline (`fluentbit/fluent-bit.conf`)
- Architecture diagram placeholder (`assets/`)

## How to Run

1. Run the log generator:
```bash
python app/log-generator.py
```

2. Use Fluent Bit to process logs from `logs/app.log` and output them as structured JSON.

3. Forward Fluent Bit output to OpenTelemetry Collector → Chronosphere.

4. Alternatively, run the Docker file
   docker-compose up --build

5. All logs should be stored in a file called log
   

## MCP server and AI links

1. [AGENTS.md](AGENTS.md) is the entry point for any AI agent: where to start, the commands, and the rule that every change keeps the AI links and MCP server current.
2. [llms.txt](llms.txt) is the short map of this repo for language models.
3. [mcp/README.md](mcp/README.md) describes the read only MCP server: tail, summarise and search the local log file, and describe the pipeline stages from the Fluent Bit and collector configs. `.mcp.json` starts it for Claude Code, and `.github/workflows/mcp.yml` runs its tests.
