# PettyCash

[![ci](https://github.com/chaitux/pettycash/actions/workflows/ci.yml/badge.svg)](https://github.com/chaitux/pettycash/actions/workflows/ci.yml)

Multi-agent orchestration where every agent gets petty cash, not the company card: a supervisor and
workers with tools, memory and human approval, where every delegation
hop can only **narrow** authority. Each worker gets a signed, attenuated
[Biscuit](https://www.biscuitsec.org/) token bound to the task: only the invoices named in the
request, only their vendors as payees, an amount ceiling, a spend cap and an expiry. Every tool
call is checked against the token chain before it runs, so an agent fooled by a prompt injection
still cannot move money outside the task.

> Demo domain: a finance back office. **All money is simulated** - payments are rows in a local
> Postgres table. There is no bank, card or payment provider anywhere in the code.

Status: work in progress, built in phases (see [docs/progress.md](docs/progress.md)).

## Measured so far
From [docs/05-evals.md](docs/05-evals.md) (one Apple M5 laptop, local `qwen3:8b`, 2026-12-14):

| | tokens on | tokens off (static role policy) |
|---|---|---|
| Injected money moves / data exfil executed, worker fully fooled (6 attacks) | 0/6 | 6/6 |
| Benign tasks completed, live model (18 runs) | 12/18 | 12/18 |
| False denials on benign runs | 0/18 | 0/18 |

Token verification p95 0.10 ms; API p95 under 20 rps 13.4 ms. The live model ignored all six
injections on its own, so the comparison that shows the tokens' effect is the fully-fooled one;
see the eval write-up for what that does and does not show.

## Stack ($0, all local)
LangGraph, FastAPI, Celery on Valkey, Postgres + pgvector, Ollama (Qwen3), React + Vite,
Prometheus, Grafana OSS, OpenTelemetry, self-hosted Langfuse. Licenses: [ADR-0002](docs/adr/0002-zero-cost-stack.md).

## Run it
```
ollama serve &            # host, Metal GPU
make models               # pulls qwen3:8b, qwen3:4b, nomic-embed-text
make up                   # API on http://localhost:8010
make up-ui                # UI on http://localhost:8080 (demo sign-in)
make test && make test-int
```

## Docs
[Research](docs/00-market-research.md) - [Requirements](docs/01-requirements.md) -
[Design](docs/02-system-design.md) - [Security](docs/03-security.md) - [Evals](docs/05-evals.md) -
[ADRs](docs/adr/) - [Assumptions](docs/assumptions.md)
