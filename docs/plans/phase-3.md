# Phase 3 plan - Repo scaffold and developer experience

## Context
Design is fixed; the repo needs a runnable skeleton before vertical slices.

## Layout
```
backend/   pyproject.toml (uv), src/agentorch/{api,agents,tools,tokens,db,worker,memory}, tests/
frontend/  Vite + React + TS (Phase 5)
infra/     docker-compose.yml, prometheus, otel-collector, grafana, keycloak realm
evals/     golden tasks + runner (Phase 6)
docs/
.claude/   agents/, skills/, commands/, hooks/, settings.json
```
Layering: `api` -> `agents`/`worker` -> `tools` -> `tokens`, `db`. Domain types live next to the code
that owns them (no separate domain package for a handful of enums).

## Steps
1. `backend/pyproject.toml` with pinned deps, ruff, mypy strict, pytest config; `uv lock`.
2. `settings.py` (pydantic-settings), JSON logging with correlation id, FastAPI app with `/healthz`
   and `/readyz` (checks Postgres and Valkey).
3. Compose: postgres (pgvector), valkey, api, worker, beat; profiles `obs` (otel, prometheus,
   grafana), `tracing` (langfuse + clickhouse + minio), `auth` (keycloak). Ollama runs on the host
   for Metal GPU access; containers reach it at `host.docker.internal:11434`.
4. Makefile: `up down test lint migrate seed eval keys backup restore`.
5. `.pre-commit-config.yaml` (ruff, ruff-format, mypy, detect-secrets-like check via our hook script).
6. `.claude/`: subagents (security-reviewer, code-reviewer, test-writer, eval-runner, docs-writer),
   skills (add-agent, add-tool, write-adr, phase-close), commands (phase-status, adr, threat-check,
   run-evals), hooks (format/lint after edits, block .env and secret-looking writes, fast tests on stop).
7. `.env.example`, `.gitignore`.

## Verification
`uv run pytest` passes the health test; `docker compose up` starts the core services and `/readyz`
returns 200.
