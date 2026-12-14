# agent-orchestrator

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
- Phase 6 (tests and evals): next.

## Commands
- `make up` (core stack, API on http://localhost:8010), `make down`, `make test`, `make lint`
- `make models` pulls local models; Ollama must be running on the host (`ollama serve`)
- Backend: `cd backend && uv run pytest -q` (unit), `-m integration` (Docker), `-m llm` (Ollama)

## Layout
- `backend/src/agentorch/`: `api` (FastAPI), `agents` (LangGraph), `tools` (registry + finance
  tools), `tokens` (Biscuit mint/attenuate/authorize), `db` (models, session), `worker` (Celery),
  `memory` (pgvector)
- `infra/` Compose and configs; `evals/` eval harness; `docs/` design, ADRs, plans, progress
