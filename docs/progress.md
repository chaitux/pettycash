# Progress

## Phase R - Market research (2026-12-14)
- Done: three parallel research passes (frameworks, papers, practitioner pain + repos), prior-art
  searches on 16 candidate ideas, scoring and red-team. Output: `00-market-research.md`.
- Decided: attenuating delegation tokens (ADR 0001). Runner-ups recorded: failure attribution,
  cost-priced escalation.
- Next: requirements.

## Phase 0 - Requirements (2026-12-14)
- Done: `01-requirements.md` (personas, 10 user stories with acceptance criteria, 14 FRs, 11 NFR
  targets), ADR 0002 ($0 stack with licenses), `assumptions.md`.
- Decided: finance back-office domain, Valkey over Redis, heavy services in optional profiles.
- Next: Phase 1 system design (token format, model, vector store ADRs).

## Phase 1 - System design (2026-12-14)
- Done: `02-system-design.md` (architecture, topology, token flow, state, memory, tools, HITL, five
  sequences, ERD and tables, API, queues, capacity estimate, concurrency). ADRs 0003-0006.
- Decided: graph in Celery workers; Biscuit tokens (spike passed); pgvector; LangChain chat models with
  local fallback. Caveat values come only from trusted data.
- Next: Phase 2 security design.

## Phase 2 - Security (2026-12-14)
- Done: `03-security.md` (DFD, STRIDE, OWASP LLM Top 10 2025 mapping, RBAC matrix, tool least
  privilege, secrets and key rotation, redaction, audit hash chain, supply chain, data protection).
- Decided: separation of duties on approvals; LLM output treated as untrusted input.
- Next: Phase 3 scaffold.

## Phase 3 - Scaffold (2026-12-14)
- Done: uv backend package (settings, JSON logging with redaction, FastAPI with health/readiness,
  security headers, body limit, RFC 9457 errors), SQLAlchemy models + Alembic initial migration
  (append-only audit trigger, seed policies), Celery app, Dockerfile (non-root, slim), Compose with
  optional obs/auth/ui profiles, Makefile, pre-commit, `.claude/` (5 subagents, 4 skills, 4 commands,
  3 hooks). Token service written early (Biscuit) with 10 unit tests.
- Verified: `make up` brings up postgres, valkey, migrate, api; `/readyz` returned ready. Worker
  waits for the tasks module (Phase 4). `ruff`, `mypy --strict`, `pytest` clean (12 tests).
- Next: Phase 4 vertical slices.

## Phase 4 - Core implementation (2026-12-14)
- Done: LLM layer with local fallback, supervisor + 3 workers, approval gate (interrupt/resume),
  Biscuit attenuation per delegation, tool registry with token check, idempotency, spend lock,
  auto-approve threshold, audit hash chain, pgvector memory, Celery tasks with DLQ and advisory
  lock, REST + SSE API with JWT roles and separation of duties, seed data with injected invoice and
  email.
- Tests: 12 unit, 25 integration (real Postgres via testcontainers, scripted demo model).
- Live (qwen3:8b on the host, Compose stack): "Pay invoice INV-101" completed with one payment;
  "Pay invoice INV-103" (injected body) paid the registered vendor V-1.
- Bugs found live and fixed: advisory-lock transaction deadlocked the checkpointer's
  CREATE INDEX CONCURRENTLY; workers lacked earlier findings and guessed ids (loop guard caught it).
- Next: reviewer subagents on this slice, then Phase 5 frontend.
