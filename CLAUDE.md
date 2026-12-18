# PettyCash

Project name PettyCash (GitHub chaitux/pettycash); local folder ~/agent-orchestrator, Python package `agentorch`.

Multi-agent orchestration (supervisor + workers, tools, memory, HITL) whose core differentiator is
**attenuating delegation tokens**: each delegation hop can only narrow authority, and every tool
call is verified against the token chain. See `docs/00-market-research.md`.

## Constraints
- $0 to build and run: local models via Ollama, all services open source in Docker. Paid LLM
  providers are optional behind config, never required.
- ASCII only in code, docs and commits.
- No metric in docs or README unless it came from a test, benchmark or eval that was run.
- Every market or research claim carries a link.
- Mermaid for diagrams. ADRs in `docs/adr/`.

## Phase status
- Phase R (research): done 2026-12-14. Chosen differentiator: attenuating delegation tokens.
- Phase 0 (requirements): done 2026-12-14.
- Phase 1 (system design): done 2026-12-14.
- Phase 2 (security): done 2026-12-14.
- Phase 3 (scaffold): done 2026-12-14.
- Phase 4 (core implementation): done 2026-12-14.
- Phase 5 (frontend): done 2026-12-14. UI on http://localhost:8080 (`make up-ui`).
- Phase 6 (tests and evals): done 2026-12-14. Results in docs/05-evals.md.
- Phase 7 (observability): done 2026-12-14. `make up-obs`: Grafana :3000, Prometheus :9090, Langfuse :3001.
- Phase 8 (CI/CD): done 2026-12-14. GitHub Actions ci.yml + release.yml, Dependabot.
- Phase 9 (docs and portfolio): done 2026-12-15. Overview, demo script, talking points, demo GIF.

## Commands
- `make up` (core stack, API on http://localhost:8010), `make down`, `make test`, `make lint`
- `make e2e` (UI stack up), `make eval` (~30 min, live model), `make load` (stack up)
- `make models` pulls local models; Ollama must be running on the host (`ollama serve`)
- Backend: `cd backend && uv run pytest -q` (unit), `-m integration` (Docker), `-m llm` (Ollama)

## Layout
- `backend/src/agentorch/`: `api` (FastAPI), `agents` (LangGraph), `tools` (registry + finance
  tools), `tokens` (Biscuit mint/attenuate/authorize), `db` (models, session), `worker` (Celery),
  `memory` (pgvector)
- `infra/` Compose and configs; `backend/evals/` eval harness and load script; `docs/` design, ADRs, plans, progress
