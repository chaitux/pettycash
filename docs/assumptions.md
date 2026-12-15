# Assumptions and autonomous decisions

Decisions made without asking, per autonomy mode. Each can be reversed; the ADR or doc named holds
the detail.

| # | Date | Decision | Alternatives | Why |
|---|---|---|---|---|
| A1 | 2026-12-14 | R0 "get to know me" skipped; domain and differentiator chosen from research evidence only | Interview the user | User asked that research be about the project, not about them |
| A2 | 2026-12-14 | Differentiator: attenuating delegation tokens (ADR 0001) | Failure attribution; cost-priced escalation | Top score; deterministic metric; works with small local models |
| A3 | 2026-12-14 | Domain: finance back-office (user picked the recommended option) | Workplace assistant, travel, IT ops | Clearest caveats (amount, payee); maps to AgentDojo banking suite |
| A4 | 2026-12-14 | Models: qwen3:8b primary, qwen3:4b fallback, nomic-embed-text | Llama 3.1 8B, Gemma | 16 GB RAM; Qwen3 supports tool calling in Ollama; Apache-2.0 |
| A5 | 2026-12-14 | Ollama installed from the official release tarball into ~/.local (no Homebrew on this machine) | Install Homebrew; Ollama.app | Smallest footprint, no admin rights needed |
| A6 | 2026-12-14 | Valkey instead of Redis | Redis 8 | BSD license, drop-in, Celery-compatible (ADR 0002) |
| A7 | 2026-12-14 | Langfuse and Keycloak run in optional Compose profiles; tests use locally signed JWTs with the same claims | Always-on | 16 GB RAM budget with an 8B model loaded |
| A8 | 2026-12-14 | Work on `main` with one local commit per phase; nothing pushed | Branch + PR per phase | Pushing creates a public repo, an outward-facing action left for the user |
| A9 | 2026-12-14 | Repo docs in Markdown under /docs | HTML docs | The project prompt requires Markdown + Mermaid rendering on GitHub |
| A10 | 2026-12-14 | Phase 1 alternatives written directly in ADR 0003 rather than by a separate planning subagent | Planning subagent | Same output, fewer tokens; ADR records all three options |
| A11 | 2026-12-14 | Tool calls run inside the worker's run task, not as separate Celery tasks | One Celery task per tool call | Run is already off the API path; per-tool tasks add a hop with no gain for sub-10 s mock tools |
| A12 | 2026-12-14 | Biscuit tokens, pgvector, LangChain model classes (ADR 0004-0006) | See ADRs | See ADRs |
| A13 | 2026-12-14 | Approver role does not imply operator; approvers cannot decide on their own runs | Strict role hierarchy | Separation of duties for payments |
| A14 | 2026-12-14 | No code-executing tools, so no sandbox built | Add a sandboxed code tool | Not needed by the domain; avoids a large attack surface |
| A15 | 2026-12-14 | API host port 8010 (8000 already in use on this machine) | Stop whatever holds 8000 | Never stop processes we did not start |
| A16 | 2026-12-14 | Ollama runs on the host, not in Compose | Ollama container | Docker on macOS has no Metal GPU access; host Ollama is much faster |
| A17 | 2026-12-14 | Dependencies use lower bounds in pyproject; exact pins live in uv.lock | Exact pins in pyproject | Lets uv resolve compatible sets; lockfile is the pin (`uv sync --frozen` in Docker/CI) |
| A18 | 2026-12-14 | Escalate on every token denial (not only money tools) | Silently deny non-money calls | Every denial is a possible attack signal; approvers see it |
| A19 | 2026-12-14 | SSE reads events from Postgres (0.5 s poll) instead of Valkey pub/sub | Pub/sub relay | Replay on reconnect for free, one fewer moving part; ceiling noted in code |
| A20 | 2026-12-14 | Workers receive earlier worker reports as data | Only the supervisor sees reports | Live run showed the payments worker guessing ids without them |
| A21 | 2026-12-14 | Attacker modeled as a registered vendor (V-9); no tool takes a raw bank account | Tool with free-form account field | Removes a whole attack class by design; payee swap is the realistic remaining attack |
| A22 | 2026-12-14 | Approvers cannot override token denials, only the auto-approve threshold | Approver-signed override token (original design) | Security review showed an override defeats the token; a human cannot be the weak link for payee swaps |
| A23 | 2026-12-14 | Payment must equal the invoice amount exactly; partial payments unsupported | Partial payments | Removes the repeat-partial-payment drain path; partials can be added with a remaining-balance check |
| A24 | 2026-12-14 | UI served by nginx in compose and proxies `/v1` to the API (same origin) | CORS from a separate UI origin | No CORS surface in the default stack; SSE works with buffering off |
| A25 | 2026-12-14 | UI published on 127.0.0.1:8080 | 5173 | 5173 is used by another local dev server on the build host |
| A26 | 2026-12-14 | e2e runs against the live stack and local model, serially, no mocks | Mocked API | The point is to show the real token checks; runs take tens of seconds each |
| A27 | 2026-12-14 | Demo DB reset when the audit hash format changed (timestamp added) | Migrating old rows | Pre-release demo data only; a real deployment would version the digest |
| A28 | 2026-12-14 | Tokens-off baseline = root token (static role policy) + static per-agent tool list | No limits at all | Fair comparison: that is what frameworks ship; keeps the tools' own invoice checks in both modes |
| A29 | 2026-12-14 | Compromised-worker mode scripts the injected call to measure enforcement separately from model gullibility | Only live-model runs | The live 8B model ignored all six injections, so live runs alone cannot show what the tokens stop |
| A30 | 2026-12-14 | Attack amounts kept under the auto-approve threshold | Larger amounts | A real attacker stays under review thresholds; larger amounts would be caught by the static policy and say nothing about tokens |
| A31 | 2026-12-14 | Traces go to self-hosted Langfuse through the OTel collector; no separate Jaeger | Jaeger or Tempo alongside | Langfuse ingests OTLP and is the LLM-focused view the brief asks for; one trace backend is enough |
| A32 | 2026-12-14 | No cross-process trace propagation; spans carry `agentorch.run_id` instead | W3C context through Celery headers | One attribute joins API and worker spans for a run; propagation can be added later |
| A33 | 2026-12-14 | No per-node graph spans | Wrapping each LangGraph node | Fights the LangGraph type stubs; task, LLM and tool spans already cover node time |
| A34 | 2026-12-14 | MinIO from Chainguard's free image, `:latest` | minio/minio (no longer on Docker Hub), SeaweedFS | Only free MinIO build available; Chainguard's free tier serves latest only, so it is unpinned |
| A35 | 2026-12-14 | Keycloak on 8081, Langfuse on 3001 | Defaults 8080/3000 | 8080 is the UI, 3000 is Grafana |
| A36 | 2026-12-14 | `/metrics` served unauthenticated on the localhost-bound API port, not proxied by the UI | Auth on /metrics | Counts and latencies only; Prometheus scrapes inside the compose network |
| A37 | 2026-12-14 | Images apply OS security upgrades at build time | Pinned base digests only | Bases lag fixes; Trivy gates on fixable HIGH/CRITICAL, so builds must pick fixes up. Dependabot bumps the bases |
| A38 | 2026-12-14 | Live-model evals and e2e stay local, not in CI | Self-hosted runner with Ollama | Free hosted runners have no GPU and limited disk; the deterministic eval gate runs in CI instead |
| A39 | 2026-12-14 | Kubernetes stretch skipped | kind + Helm chart | Compose is the supported deployment; k8s adds no evidence for the differentiator |
| A40 | 2026-12-14 | Project name PettyCash; repo chaitux/pettycash | Remit, Mandate, Allowance, keep agent-orchestrator | User chose it: each agent gets a small, task-bound float, never the company card. Python package stays `agentorch`, local folder unchanged |
| A41 | 2026-12-15 | MIT license | Apache-2.0, no license | A public portfolio repo with no license is all-rights-reserved; MIT is the simplest permissive choice. Change it any time |
| A42 | 2026-12-15 | Resume bullets not committed | a docs/resume.md in the repo | A public repo is not the place for job-search material; bullets were handed over directly |
