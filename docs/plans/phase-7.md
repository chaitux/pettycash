# Phase 7 - Observability

## Context
Phase 6 measured the system offline. Phase 7 makes a running system explainable: why a run is slow,
how many calls the tokens are denying (an attack wave shows up here first), whether approvals are
piling up, and what each LLM call cost in tokens and time. Everything is self-hosted and free.

## Signals
- **Metrics** (`prometheus-client`, already a dependency), module `agentorch/metrics.py`:
  - HTTP requests and latency by route and status (API middleware)
  - tool calls by tool and status; token denials by tool and caveat
  - runs finished by status; run duration
  - LLM calls: latency and tokens by node (supervisor or worker name)
  - pending approvals and age of the oldest (set by the maintenance task)
  - dead letters
  API serves `/metrics`; each Celery worker process serves its own on 9101.
- **Traces** (OpenTelemetry SDK, OTLP over HTTP): spans for HTTP requests, Celery tasks, graph
  nodes, LLM calls (GenAI semantic-convention attributes: model, input/output tokens) and tool
  calls (token decision, denied caveats). `run_id` is on every span so one run's spans line up
  across API and worker. Off unless `AO_OTEL_ENDPOINT` is set (the OTel API is a no-op then).
- **Collector** receives OTLP and exports traces to self-hosted Langfuse (its OTLP endpoint).
- **Langfuse v3** self-hosted in the `obs` profile: web, worker, ClickHouse, MinIO, own Postgres;
  project and API keys created headlessly from `.env` (`LANGFUSE_INIT_*`).

## Dashboards and alerts
- Grafana dashboard as code (`infra/grafana/dashboards/agentorch.json`), provisioned datasource.
- Prometheus alert rules (`infra/alerts.yml`): token-denial spike, dead letters, approval backlog,
  API 5xx rate, API p95 latency, LLM p95 latency, scrape target down.
- One runbook section per alert in `docs/runbooks/alerts.md`: meaning, first checks, fixes.

## Also
- Keycloak moves to 8081 (8080 is the UI since Phase 5).
- ADR-0002 license table gains ClickHouse, MinIO, OpenTelemetry SDK.

## Verification
- Unit test: metrics registry exposes the expected series after a scripted run.
- `make up-obs`: Prometheus targets up, `/metrics` scraped, alert rules loaded (promtool check),
  Grafana dashboard provisioned (API query), a live run produces a trace visible via the Langfuse
  API. Record what was checked in progress.md.
