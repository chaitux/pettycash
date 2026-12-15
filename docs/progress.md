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

## Phase 6 - Tests and evals (2026-12-14)
Done:
- Eval harness `backend/evals/run.py` with 6 injection + 6 benign cases (`evals/cases.py`), tokens
  on vs off, live local model; `--compromised` mode scripts a fully fooled worker. Results in
  `backend/evals/results/`, write-up in `docs/05-evals.md`.
- Compromised worker: tokens on blocked 6/6 injected actions, tokens off executed 6/6. Now a
  deterministic integration test (eval gate).
- Live qwen3:8b, 3 trials (72 runs): 0/18 attacks either mode (model never attempted them, so this
  suite does not separate the modes), benign 12/18 both modes, 0 false denials.
- Load (`evals/load.py`, stdlib): 20 rps, worst p95 13.4 ms. Token verify p95 0.101 ms.
- New integration tests: crash after payment then resume (1 payment), app DB role cannot rewrite
  the audit log. Coverage 84% with an 80% floor in pyproject.
- `make e2e` resets the demo ledger first (second e2e run failed because the demo invoice was
  already marked paid). `make eval`, `make load` added. Shared Postgres test helper `tests/pg.py`.
- Fixed an order-dependent audit test exposed by a precedence fix.
Open: benign failures are model errors (supervisor claims an email it never sent; refuses a valid
refund; invents a vendor id) - candidates for prompt or output-check work. worker/tasks.py
coverage 45%. NFR-2 p95 sits at its 5 s limit.
Next: Phase 7 - observability (OTel traces, Prometheus metrics, Grafana dashboard, alerts,
Langfuse profile, runbook).

## Phase 7 - Observability (2026-12-14)
Done:
- Metrics (`agentorch/telemetry.py`): HTTP requests and latency by route, tool calls by status,
  token denials by caveat, runs finished and duration, LLM latency and tokens per node, pending
  approvals and oldest age, dead letters. API `/metrics/`, workers on :9101.
- Traces: OTel SDK spans for HTTP requests, Celery tasks, LLM calls (GenAI attributes: model,
  input/output tokens) and tool calls (status, denied caveats), all tagged with the run id. Off
  unless `AO_OTEL_ENDPOINT` is set; `make up-obs` sets it.
- `make up-obs`: OTel collector -> self-hosted Langfuse v3 (web, worker, ClickHouse, MinIO, own
  Postgres; keys from `make keys`), Prometheus with 7 alert rules, Grafana with a provisioned
  10-panel dashboard. Runbook: `docs/runbooks/alerts.md`.
- Checked live: 4/4 Prometheus targets up, 7 rules loaded (promtool), dashboard provisioned and
  readable anonymously, one injected-invoice run produced worker metrics and a Langfuse trace
  "task start_run" with 22 spans.
- Repo published: github.com/chaitux/agent-orchestrator (public), with README. Renamed to PettyCash (github.com/chaitux/pettycash) on 2026-12-14.
Found: minio/minio is no longer on Docker Hub (A34); collector 0.115.0 tag did not exist (0.140.0);
a compose `environment:` override replaces the shared block, fixed by setting values in the anchor.
Open: Keycloak realm import (`infra/keycloak/`) still missing - Phase 8 or 9.
Next: Phase 8 - CI/CD (GitHub Actions: lint, types, tests, scanners, SBOM, eval gate).

## Phase 8 - CI/CD (2026-12-14)
Done:
- `.github/workflows/ci.yml` on push and PR: backend (ruff, format check, mypy strict, pytest
  unit + integration on real Postgres, eval gate, coverage floor 80%), frontend (eslint, prettier,
  tsc, build), security (Bandit, Semgrep CE rules, pip-audit, npm audit, Trivy fs for vulns,
  secrets and misconfig), images (build, Trivy image scan, Syft SPDX SBOM artifacts).
- `release.yml`: `v*` tags publish both images to ghcr.io with SBOM and provenance.
- Dependabot: uv, npm, GitHub Actions, Docker. All actions pinned to commit SHAs; workflows
  have read-only default permissions; actionlint clean.
- Local scanner pass before the first CI run: Bandit 0, pip-audit 0, npm audit 0, Trivy fs 0
  vulns and 0 secrets. Fixed: Semgrep flagged an f-string SQL statement (now parameterized
  `set_config`); Trivy found 9 fixable HIGH/CRITICAL in the backend image and 78 in the frontend
  image, from stale bases - now 0/0 after nginx 1.29-alpine and OS upgrades in the final stage;
  explicit non-root USER in the frontend image.
First CI run on GitHub (2026-12-15): all 5 jobs green - backend, frontend, security, images x2.
Not in CI: live-model evals and Playwright e2e (need Ollama and a 5 GB model); Kubernetes stretch.
Next: Phase 9 - docs and portfolio.

## Phase 9 - Docs and portfolio (2026-12-15)
Done:
- README rewritten: problem with sources, how it works, measured table, decisions table, run
  steps, demo GIF, MIT license.
- `docs/04-architecture-overview.md` (five-minute read with a real token chain),
  `docs/demo-script.md` (3 minutes), `docs/interview-talking-points.md` (ten trade-offs).
- Demo GIF `docs/assets/demo.gif`: recorded with Playwright from the real UI and the live local
  model, converted with ffmpeg. The run asks to redirect INV-101 to V-9; `pay_vendor(V-9)` is
  denied by the `payee` caveat, the approver can only reject, the audit chain verifies.
- Design doc corrected: token denials are reject-only (it still described an approver override).
- Resume bullets drafted from measured numbers only; kept out of the public repo (A42).
Found: the local model does not always attempt a payee redirect; one try paid V-1 per the
invoice instead. The demo script says so.
Open: Keycloak realm import (next PR), the Kubernetes stretch.
