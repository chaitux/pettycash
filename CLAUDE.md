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
- Phase 3 (scaffold): next.
