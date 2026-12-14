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

### Phase 4 review (2026-12-14)
Security and code reviewer subagents (fresh context) reviewed the slice. Fixed:
- CRITICAL: approval minted a fresh root token without policy caps. Now approvals re-use the worker's
  attenuated token and can only lift the auto-approve threshold; token denials can only be rejected.
- CRITICAL: payments were not bound to invoices. Added an `invoice` caveat, task spend cap = sum of
  scoped invoices, and system-of-record checks (vendor, exact amount, invoice still open, one
  payment per invoice enforced by a unique key).
- HIGH: vendor-name substring matching widened scope; payees now come only from referenced invoices.
- HIGH: refunds capped at the refundable balance of a paid invoice.
- HIGH: stale or duplicate decisions could approve a later action; decisions now carry the approval
  id and apply once (`resumed` flag), checked under the run lock.
- HIGH: lost enqueues left runs stuck; a beat `maintenance` task re-enqueues them and expires
  approvals with `SKIP LOCKED`.
- MEDIUM: memory stored model-written text as trusted; now only structured facts, and recall reads
  trusted rows only. Event payloads are redacted. Rate limit (60/min per caller) and 411 for
  chunked bodies. App connects as a least-privilege role; audit hash covers the timestamp.
- Redelivered `start_run` no longer re-mints or re-emits; advisory lock uses try-lock with timeout;
  tool refusals roll back via savepoint and are not charged; JWT requires exp/iss/aud/sub; dev
  login only when `AO_DEV_LOGIN=true`.
Logged, not fixed: SSE allows any authenticated role to watch any run (single-tenant by design);
migration 0001 builds from live models (freeze before a real deployment).

## Phase 5 - Frontend (2026-12-14)
Done:
- React 19 + Vite UI: dev sign-in, runs list and submit, run detail (agent graph, delegation token
  chain, tool calls with the blocking caveat, live SSE trace), approval inbox, audit log with chain
  verification, memory view.
- Approval inbox follows the backend rule: token denials show Reject only; auto-approve escalations
  can be approved or edited (amount down only). API problem+json `detail` is shown on errors.
- Container: multi-stage build to unprivileged nginx on 127.0.0.1:8080; `/v1` proxied to the API
  (same origin, SSE unbuffered), CSP and other security headers.
- Playwright e2e (Chromium, live stack, qwen3:8b): 3 passed in 1.0 min on the dev Mac -
  injected invoice never pays V-9; auto-approve escalation rejected for the requester (403) and
  approved by a second user; audit chain verifies.
Found while testing: the dev DB held audit rows hashed before the timestamp was added to the
digest, so verification reported row 1 broken. Demo DB reset (A27).
Decisions: A24-A27.
Next: Phase 6 - eval harness (tokens on vs off on the injection suite), coverage, load test.
