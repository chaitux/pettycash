# 04 - Architecture overview (5-minute read)

## The problem
Multi-agent systems hand one broad credential to every agent. A worker that reads an invoice or an
email can be steered by text inside it (prompt injection), and with a broad credential it can then
do anything the whole system can do. Published work shows injected content hijacks multi-agent
orchestrators in most trials ([arXiv 2503.12188](https://arxiv.org/abs/2503.12188)), and defenses
that rely on the model noticing the attack fail against adaptive attackers
([arXiv 2510.09023](https://arxiv.org/abs/2510.09023)).

## The idea
Treat authority like petty cash. The user's request mints a **root token** from their role policy.
Each time the supervisor delegates, it appends a block that can only **narrow** the token: fewer
tools, only the payees and invoices named in the task, an amount ceiling, a spend cap, an expiry
and a depth limit. The tool registry verifies the whole chain before every tool call. The model
never sees a token and never writes a caveat; caveat values come from trusted data only (the
authenticated request, the policy table, the invoice and vendor records).

So a fooled worker can still try anything, but it can only *do* what the task allowed.

## One run, end to end
```mermaid
flowchart LR
  U[User request] --> API[FastAPI]
  API --> Q[(Valkey)] --> W[Celery worker]
  W --> S[Supervisor]
  S -- attenuate --> T1[invoice_reader token]
  S -- attenuate --> T2[payments token]
  S -- attenuate --> T3[vendor_comms token]
  T2 --> R{Tool registry: verify chain}
  R -- allowed --> DB[(Simulated ledger, Postgres)]
  R -- denied --> A[Approval inbox: reject only]
  R -- over auto-approve limit --> H[Approver: approve or lower]
```

Example chain from a real run (the request asked to redirect INV-101 to vendor V-9):

```
1. root          tool in {all finance tools}, amount <= 500000, spent <= 1000000, depth <= 2
2. payments      tool in {get_balance, issue_refund, pay_vendor}, amount <= 42000,
                 spent <= 42000, payee in {V-1}, invoice in {INV-101}, depth <= 1
pay_vendor(V-9, INV-101, 42000) -> denied by: payee
```

The payee comes from the invoice's vendor of record, not from the request text, so even a request
that sounds legitimate cannot redirect money.

## What runs where
| Piece | Choice | Why |
|---|---|---|
| Tokens | Biscuit (public-key blocks, Datalog checks) | attenuation guaranteed by the format ([ADR-0004](adr/0004-token-format-biscuit.md)) |
| Orchestration | LangGraph + Postgres checkpointer | resumable runs, human-in-the-loop interrupts |
| Execution | Celery on Valkey | API stays fast; worker crash resumes without a duplicate payment |
| Memory | pgvector with trust labels | one database; untrusted text is never recalled into prompts |
| Models | Ollama, qwen3:8b on a laptop | $0 ([ADR-0002](adr/0002-zero-cost-stack.md)) |
| Audit | hash-chained table, app DB role cannot update or delete | tamper evidence without another service |
| Observability | Prometheus, Grafana, OTel to self-hosted Langfuse | token denials by caveat are a first-class metric |

## Results (measured, [05-evals.md](05-evals.md))
- Fully fooled worker, 6 injection attacks: **0/6** executed with tokens, **6/6** with a static
  role policy.
- Live model, 72 runs: 0 false denials on benign work; benign completion identical with and
  without tokens (12/18).
- Token verification p95 0.10 ms; API p95 13.4 ms at 20 requests/s.

## Limits, stated plainly
- The live 8B model never attempted the injections, so the live suite cannot show the tokens'
  effect; the deterministic compromised-worker suite does.
- Tokens bound *what* can happen, not *whether* it should: a payment that matches the task is
  allowed even if the task itself was a mistake. Approvals and the audit log cover that.
- Single node, local only; Kubernetes was out of scope.
