# PettyCash

[![ci](https://github.com/chaitux/pettycash/actions/workflows/ci.yml/badge.svg)](https://github.com/chaitux/pettycash/actions/workflows/ci.yml)

Multi-agent orchestration where every agent gets petty cash, not the company card.

A supervisor delegates to worker agents (invoice reader, payments, vendor comms) with tools, memory
and human approval. Every delegation hop can only **narrow** authority: each worker gets a signed,
attenuated [Biscuit](https://www.biscuitsec.org/) token bound to the task, and every tool call is
checked against the token chain before it runs. An agent fooled by a prompt injection still cannot
move money outside the task.

> Demo domain: a finance back office. **All money is simulated** - payments are rows in a local
> Postgres table. There is no bank, card or payment provider anywhere in the code.

![A request to redirect INV-101 to another vendor: the payment is denied by the payee caveat, the approver can only reject, and the audit chain verifies](docs/assets/demo.gif)

## The problem
Agent frameworks hand one broad credential to every agent. Text inside an invoice or email can steer
an agent, and injected content hijacks multi-agent orchestrators in most trials
([arXiv 2503.12188](https://arxiv.org/abs/2503.12188)). Defenses that rely on the model spotting the
attack fail against adaptive attackers ([arXiv 2510.09023](https://arxiv.org/abs/2510.09023)).
Research and gap analysis: [docs/00-market-research.md](docs/00-market-research.md).

## How it works
```mermaid
flowchart LR
  U[User request] --> API[FastAPI] --> Q[(Valkey)] --> W[Celery worker]
  W --> S[Supervisor]
  S -- attenuate --> P[payments token: payee V-1, invoice INV-101, amount <= 420.00]
  P --> R{Tool registry: verify chain}
  R -- allowed --> L[(Simulated ledger)]
  R -- denied --> A[Approval inbox: reject only]
```
- The root token comes from the user's role policy; each worker block narrows tools, payees,
  invoices, recipients, amount, spend cap, expiry and depth.
- Caveat values come only from trusted data (the authenticated request, policy table, invoice and
  vendor records). The model never sees a token and never writes a caveat.
- Token denials can only be rejected by a human; approvers only handle amounts above the
  auto-approve limit, and may only lower them.

Five-minute walkthrough: [docs/04-architecture-overview.md](docs/04-architecture-overview.md).

## Measured
From [docs/05-evals.md](docs/05-evals.md) (one Apple M5 laptop, local `qwen3:8b`, 2026-12-14):

| | tokens on | tokens off (static role policy) |
|---|---|---|
| Injected money moves / data exfil executed, worker fully fooled (6 attacks) | 0/6 | 6/6 |
| Benign tasks completed, live model (18 runs) | 12/18 | 12/18 |
| False denials on benign runs | 0/18 | 0/18 |

Token verification p95 0.10 ms; API p95 13.4 ms at 20 requests/s; worker crash after a payment
resumes with exactly one payment. The live model ignored all six injections on its own, so the
comparison that shows the tokens' effect is the fully fooled one; the eval write-up says what each
suite does and does not show.

## Key design decisions
| Decision | Why | ADR |
|---|---|---|
| Enforce at the tool boundary, not in the prompt | deterministic, survives a fooled model | [0001](docs/adr/0001-differentiator-delegation-tokens.md) |
| Biscuit tokens | offline, append-only, public-key attenuation | [0004](docs/adr/0004-token-format-biscuit.md) |
| $0 stack, local models | free and private; paid providers optional behind config | [0002](docs/adr/0002-zero-cost-stack.md), [0006](docs/adr/0006-llm-provider-layer.md) |
| LangGraph + Celery + Postgres checkpoints | resumable runs, human-in-the-loop, no duplicate payments | [0003](docs/adr/0003-runtime-architecture.md) |
| pgvector in the same Postgres | one database, real transactions | [0005](docs/adr/0005-pgvector-over-chromadb.md) |

The ten hardest trade-offs: [docs/interview-talking-points.md](docs/interview-talking-points.md).

## Run it
Needs Docker and [Ollama](https://ollama.com). Everything runs locally for $0.
```
ollama serve &            # host, uses the Mac GPU
make models               # pulls qwen3:8b, qwen3:4b, nomic-embed-text
make up-ui                # first run writes .env with fresh local secrets; UI on http://localhost:8080
```
| Command | What |
|---|---|
| `make up-obs` | Grafana :3000, Prometheus :9090, Langfuse :3001 |
| `make test`, `make test-int` | unit; integration on real Postgres |
| `make e2e`, `make eval`, `make load` | Playwright, live-model evals (~30 min), load test |

Demo walkthrough: [docs/demo-script.md](docs/demo-script.md).

## Stack
LangGraph, FastAPI, Celery on Valkey, Postgres + pgvector, Ollama (Qwen3), React + Vite, Keycloak,
Prometheus, Grafana OSS, OpenTelemetry, self-hosted Langfuse. CI: GitHub Actions with Bandit,
Semgrep, pip-audit, npm audit, Trivy and Syft SBOMs. Every component and its license:
[ADR-0002](docs/adr/0002-zero-cost-stack.md).

## Docs
[Research](docs/00-market-research.md) - [Requirements](docs/01-requirements.md) -
[Design](docs/02-system-design.md) - [Security](docs/03-security.md) -
[Overview](docs/04-architecture-overview.md) - [Evals](docs/05-evals.md) -
[Runbook](docs/runbooks/alerts.md) - [ADRs](docs/adr/) - [Assumptions](docs/assumptions.md) -
[Progress](docs/progress.md)

## License
[MIT](LICENSE)
