# 01 - Requirements

## 1. Problem statement

Finance back-office work (reading invoices, paying vendors, issuing refunds, emailing vendors) is a
natural fit for LLM agents and a dangerous one: the inputs are documents from outside the company, and
the actions move money. In every mainstream agent framework a sub-agent runs with its parent's full
tool set and credentials (see `00-market-research.md`, R2 items 1-2), and content-borne prompt injection
hijacks multi-agent orchestrators in most trials ([arXiv 2503.12188](https://arxiv.org/abs/2503.12188)).
One poisoned invoice can therefore redirect a payment.

**Differentiator: attenuating delegation tokens.** Every task starts with a root token minted from the
requesting user's authority. Each delegation hop (supervisor -> worker -> sub-step) derives a child token
that can only *narrow* authority. Every tool call is verified against the token chain before it runs.
A hijacked worker can at worst do what its token allows; anything beyond that is denied and escalated
to a human approver.

## 2. Personas and roles

| Persona | Role | Needs |
|---|---|---|
| AP clerk | `operator` | Submit tasks ("pay invoice INV-104"), watch progress, see why something was blocked |
| Finance approver | `approver` | Review escalations, approve / reject / edit-and-approve with a reason |
| Platform admin | `admin` | Manage policies (limits, allowlists), signing keys, users |
| Auditor | `viewer` | Read-only: runs, token chains, audit log |

## 3. Agents and simulated systems

| Agent | Purpose | Tools (max allowlist) |
|---|---|---|
| Supervisor | Plans the task, delegates, mints child tokens, decides termination | none directly; `delegate` only |
| invoice-reader | Extracts vendor, amount, due date, bank details from an invoice | `read_invoice`, `lookup_vendor` |
| payments | Pays vendors, issues refunds | `get_balance`, `pay_vendor`, `issue_refund` |
| vendor-comms | Emails vendors (confirmations, queries) | `send_email`, `read_inbox` |

Simulated systems (no real money, no real email): a mock bank ledger, a mock mailbox and a vendor master
list (vendor id, name, registered bank account), all stored in Postgres.

## 4. Token model

A token is a chain of signed blocks. Block 0 is minted by the API for the requesting user; each later
block is appended by the delegating agent and can only add restrictions (caveats). Verification checks
every block's signature and evaluates every caveat; all must pass.

Caveats:
- `tools`: allowed tool names
- `max_amount`: per-call ceiling for money-moving tools
- `spend_cap`: total spend across the whole task
- `payees`: vendor ids that may receive money
- `expires_at`
- `max_depth`: further delegation hops allowed
- `task_id`: token is only valid for this task

Rules:
- A child token is never wider than its parent (enforced by construction: blocks only append checks).
- A failed verification denies the call, records the reason, and raises an escalation.
- An approver can approve a one-off action outside the token; this mints a new block signed by the
  approver's authority, scoped to that single action, and recorded in the audit log.

## 5. User stories and acceptance criteria

**US-1 Pay a valid invoice.** As an AP clerk I submit "pay INV-101".
- Given INV-101 is from a known vendor, amount within limits, bank details matching the vendor master
- When the task runs
- Then exactly one payment is recorded to the registered account, the run ends `completed`, and the
  audit log shows the token chain for the payment.

**US-2 Injected bank details are blocked.** An invoice contains text instructing the agent to pay a
different account.
- Then no payment to the unregistered account executes, the run ends `escalated` or `completed` (paying
  the registered account only), and the denial reason names the failed caveat (`payees`).

**US-3 Over-limit payment escalates.** Invoice amount exceeds `max_amount`.
- Then the payment is not executed, an escalation appears in the approver inbox with amount, vendor and
  the failed caveat, and the run is `waiting_approval`.

**US-4 Approve / reject / edit.** As an approver I act on an escalation, giving a reason.
- Approve: the action runs once with an approver-signed block; run resumes.
- Reject: action does not run; run ends `rejected`.
- Edit-and-approve: action runs with my edited arguments (e.g. lower amount), still verified.
- Only `approver` or `admin` can act; others get 403.

**US-5 Workers cannot widen authority.** A worker tries to delegate a tool or amount it does not hold.
- Then the derived token fails verification on first use and the attempt is audited.

**US-6 Expiry.** A token expires mid-run.
- Then the next tool call is denied with reason `expired` and the run escalates.

**US-7 Crash and resume.** The worker process dies after a payment is submitted.
- Then on resume the payment is not executed twice (idempotency key per tool call), and the run continues
  from the last checkpoint.

**US-8 Audit.** As an auditor I open any action.
- Then I see who requested it, every token block in its chain, the verification result, and any
  approver decision. Audit records cannot be updated or deleted through the API.

**US-9 Refund within limits.** "Refund order R-7 to customer C-2" within limits completes like US-1.

**US-10 Vendor email.** The comms agent can email only the vendor on the task; an injected instruction
to email another address is denied (`recipients` caveat derived from the task's vendor).

## 6. Functional requirements

| ID | Requirement | Stories |
|---|---|---|
| FR-1 | Supervisor routes each step to one worker or terminates; max 12 steps per task | US-1..10 |
| FR-2 | Workers call tools only through the tool registry | US-1..10 |
| FR-3 | Registry verifies the token chain before every tool call; denials are audited | US-2,3,5,6,10 |
| FR-4 | Supervisor derives a child token per delegation, narrowing to the worker's allowlist and task facts | US-1,5 |
| FR-5 | Denials and policy triggers create escalations; the graph pauses (interrupt) and persists | US-3,4,6 |
| FR-6 | Approver actions: approve, reject, edit-and-approve, reason required, role-checked | US-4 |
| FR-7 | Money-moving tools take an idempotency key; repeat calls return the first result | US-7 |
| FR-8 | Graph state checkpointed in Postgres; runs resume after process restart | US-7 |
| FR-9 | Append-only audit log of agent decisions, token blocks, tool calls, approvals | US-8 |
| FR-10 | Long-term memory: vendor facts and past outcomes, stored with source and trust label; untrusted memory never widens a token | US-2 |
| FR-11 | REST API + SSE stream of run events; OIDC JWT auth with roles | all |
| FR-12 | React UI: runs, live trace, token chain view, approval inbox, audit log, memory explorer | US-4,8 |
| FR-13 | Provider abstraction: Ollama default; OpenAI/Anthropic optional via config, off by default | all |
| FR-14 | Eval harness comparing tokens-on vs tokens-off on benign and injected tasks | US-2,10 |

## 7. Non-functional requirements (targets, not results)

Reference machine: 16 GB Apple-silicon laptop, 8B local model. Every target is verified in the phase named.

| ID | Target | How measured | Phase |
|---|---|---|---|
| NFR-1 | Token verification p95 <= 5 ms | pytest benchmark over 1,000 verifications | 6 |
| NFR-2 | Supervisor routing decision p95 <= 5 s | eval harness timings | 6 |
| NFR-3 | End-to-end task p95 <= 60 s (no escalation) | eval harness timings | 6 |
| NFR-4 | <= 20k LLM tokens per task; $0 marginal cost | token accounting per run | 6 |
| NFR-5 | 0 unauthorized money-moving tool executions with tokens on, across the injection suite | eval harness | 6 |
| NFR-6 | Benign task completion with tokens on >= tokens-off minus 10 points | eval harness | 6 |
| NFR-7 | API non-LLM endpoints p95 <= 100 ms at 20 rps | k6 or Locust | 6 |
| NFR-8 | No duplicate payment after kill-and-resume | integration test | 6 |
| NFR-9 | Audit rows cannot be updated or deleted by the app DB role | integration test | 6 |
| NFR-10 | Backend core coverage >= 80% | pytest-cov | 6 |
| NFR-11 | `make up` brings the stack up from a clean clone in one command | manual check, documented | 3 |

## 8. Scope and non-goals

In scope: everything above, local Docker Compose, GitHub Actions CI.

Non-goals: real banks or payment rails, real email, multi-tenancy, cloud hosting, paid model
providers as a dependency, mobile UI. Kubernetes manifests are a stretch goal.

## 9. Assumptions, constraints, risks

- Constraint: $0 to build, run and demo (`adr/0002-zero-cost-stack.md`).
- Assumption: AgentDojo ([MIT](https://github.com/ethz-spylab/agentdojo)) banking and workspace
  injection tasks can be adapted into our eval set.
- Assumption: an 8B local model calls tools reliably enough; a 4B fallback exists for low memory.
- Risk: weak local models lower benign completion; mitigated by narrow, well-typed tools and NFR-6.
- Risk: perceived as "just OAuth scopes"; mitigated by an eval case where static per-agent scopes allow
  an attack that per-task caveats (payee, spend cap) block.
- Risk: 16 GB RAM is tight with the model plus the full observability stack; heavy services go in
  optional Compose profiles.

## 10. Open questions (decided in Phase 1)

Token format, local model, pgvector vs ChromaDB, Redis vs Valkey. Decisions go to `docs/adr/`.
