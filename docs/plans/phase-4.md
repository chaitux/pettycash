# Phase 4 plan - Core implementation (vertical slices)

## Context
Turn the design into a working system: API -> queue -> graph -> registry -> token check -> DB.

## Slices
1. LLM layer: `agents/llm.py` (Ollama primary + fallback, JSON-schema output for the supervisor,
   token accounting). Paid providers import lazily, only when configured.
2. Supervisor + workers: `agents/graph.py`, `agents/prompts.py`; loop guard, step and token limits.
3. Tool registry + finance tools over mock systems: `tools/registry.py`, `tools/finance.py`.
4. Delegation: `agents/delegation.py` derives caveats from the request ids, policy and vendor
   master only.
5. Memory: `memory/store.py` (pgvector, provenance + trust label, optional on embedder failure).
6. Celery: `worker/tasks.py` (start, resume, SLA expiry, dead letters, advisory lock per run).
7. HITL: approval gate node with `interrupt`, approver single-action token, API decision endpoint.
8. Guardrails: max steps, per-run token budget, loop guard, statement timeout per tool, money
   tools never auto-retried, idempotency keys.

## Verification
Unit + integration tests (testcontainers Postgres) with a scripted demo model; one live run per
scenario against the Compose stack and local Ollama.
