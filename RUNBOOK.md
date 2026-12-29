# Runbook: Mezmo, Fluent Bit and Chronosphere pipeline MVP

Use this when the app misbehaves in production. It is written so a human can act alone, with no AI session available. The rules behind it are in `CODING_RULES.md`. Update this file in the same pull request as any change to how the app runs.

## 1. What runs where

A local demo with `docker-compose.yml`: a Python log generator writes to `logs/`, Fluent Bit parses it (`fluentbit/`), and an OpenTelemetry Collector (`otel-collector/`) forwards to Chronosphere. Nothing here runs in production.

## 2. When the pipeline stops

1. `docker compose ps` to see which service stopped.
2. `docker compose logs --tail=100 <service>` for log-generator, fluentbit or otel-collector.
3. Check that `logs/app.log` is growing, then that Fluent Bit output shows records, then the collector's export errors. The first step where data stops is the broken one.

## 3. Restart and roll back

1. `docker compose down` then `docker compose up --build`.
2. To roll back a config change, check out the previous version of the config file with git.

## 4. Rotate a key

The Chronosphere API token belongs in an environment variable read by the collector, never in `otel-collector.yaml` itself. Create a new token in Chronosphere, update the variable, restart the collector, revoke the old token.

## 5. Known gaps found while writing this

Images use the `latest` tag, so a rebuild can change behaviour without a code change. Pin versions.
