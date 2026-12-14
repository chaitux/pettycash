# ADR 0002 - $0 stack, every component free and self-hosted

Status: accepted (2026-12-14)

## Context
Hard constraint: nothing may cost money to build, run or demo. No paid APIs, no card, no trials.

## Decision
Local open-weight models through Ollama, all services self-hosted in Docker Compose, OSS scanners,
GitHub Actions on a public repo. Paid LLM providers exist only as optional adapters, off by default.

Reference machine: Apple M5, 16 GB RAM. Models chosen to fit:
primary `qwen3:8b`, fallback `qwen3:4b`, embeddings `nomic-embed-text`.

## Components and licenses

Licenses checked via the GitHub API or the project's own license page on 2026-12-14.

| Component | Use | License |
|---|---|---|
| Ollama | Local model runtime | MIT |
| Qwen3 8B / 4B | LLMs | Apache-2.0 |
| nomic-embed-text | Embeddings | Apache-2.0 |
| Python 3.12 | Backend | PSF |
| LangGraph | Orchestration | MIT |
| FastAPI | API | MIT |
| Celery | Async tasks | BSD-3-Clause |
| Valkey | Broker / cache (Redis-compatible) | BSD-3-Clause |
| PostgreSQL | State, checkpoints, audit | PostgreSQL License |
| pgvector | Vector memory | PostgreSQL License |
| biscuit-python | Attenuating tokens | Apache-2.0 |
| Keycloak | OIDC provider | Apache-2.0 |
| React, Vite, TypeScript | Frontend | MIT / MIT / Apache-2.0 |
| Langfuse (self-hosted, OSS core) | LLM tracing | MIT core (ee directories excluded) |
| OpenTelemetry Collector, Python SDK | Telemetry | Apache-2.0 |
| ClickHouse | Langfuse trace store | Apache-2.0 |
| MinIO (Chainguard free image) | Langfuse event blobs | AGPL-3.0 |
| prometheus-client | Metrics | Apache-2.0 |
| Prometheus | Metrics | Apache-2.0 |
| Grafana OSS | Dashboards | AGPL-3.0 |
| pytest, ruff, mypy | Test, lint, types | MIT |
| Playwright | E2E tests | Apache-2.0 |
| Bandit, pip-audit | Python security | Apache-2.0 |
| Semgrep CE | SAST | LGPL-2.1 |
| Trivy, Syft | Image scan, SBOM | Apache-2.0 |
| AgentDojo | Injection task source | MIT |
| Docker Engine / Compose | Runtime | Apache-2.0 (Docker Desktop free for personal use) |
| GitHub Actions | CI | Free for public repos |

## Consequences
- Valkey replaces Redis because Redis 8 is tri-licensed (RSALv2 / SSPLv1 / AGPLv3); Valkey is a
  BSD-licensed drop-in and Celery's `redis://` transport works unchanged.
- Langfuse v3 self-hosting needs ClickHouse and object storage; it runs in an optional `tracing`
  Compose profile so the default stack fits in 16 GB alongside the model.
- Results quoted in docs come from local models and may be lower than hosted frontier models would give.
