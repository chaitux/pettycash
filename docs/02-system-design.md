# 02 - System design

Decisions referenced: ADR 0003 (runtime), 0004 (Biscuit tokens), 0005 (pgvector), 0006 (LLM layer).

## 1. Architecture

```mermaid
flowchart LR
  UI[React UI] -->|REST + SSE, OIDC JWT| API[FastAPI]
  API -->|enqueue run / resume| Q[(Valkey broker)]
  Q --> W[Celery worker]
  W -->|LangGraph run| G[Supervisor + workers]
  G -->|every tool call| TR[Tool registry]
  TR -->|verify chain| TV[Token verifier]
  TS[Token service] -->|mint root / attenuate| G
  TR --> SIM[(Mock bank, mailbox, vendor master)]
  G --> LLM[Ollama local models]
  W --> PG[(Postgres + pgvector: checkpoints, runs, audit, memory)]
  API --> PG
  W -->|events pub/sub| Q
  Q -->|events| API
  KC[Keycloak OIDC] -.JWKS.-> API
  W -.OTel.-> OBS[OTel collector -> Prometheus/Grafana, Langfuse]
```

| Component | Responsibility |
|---|---|
| API (FastAPI) | AuthN/AuthZ, create runs, approvals, read models, SSE relay. No LLM calls. |
| Worker (Celery) | Executes graph steps, tool calls, resumes after approval; beat runs SLA timeouts. |
| **Token service** | Mints root token from the requesting user's policy; derives child tokens per delegation from trusted task facts. |
| **Token verifier** | Called by the tool registry before every tool; evaluates the chain plus runtime facts (tool, amount, payee, spent, time, depth). |
| Tool registry | Typed tool definitions (Pydantic args), timeout, idempotency, dry-run, audit. |
| Memory | pgvector store with provenance and trust labels; retrieval returns labeled snippets. |
| Audit log | Append-only, hash-chained table; DB role cannot UPDATE/DELETE. |

## 2. Agent topology

```mermaid
flowchart TD
  S[Supervisor] -->|delegate + child token| IR[invoice-reader]
  S -->|delegate + child token| P[payments]
  S -->|delegate + child token| C[vendor-comms]
  IR --> S
  P --> S
  C --> S
  S -->|denial or policy trigger| H[approval gate: interrupt]
  H --> S
  S --> E[end]
```

- **Routing:** the supervisor LLM returns a structured decision `{next: worker|finish, instruction}`
  (Pydantic schema, validated). Invalid output is retried once, then the run fails safely.
- **Termination:** `finish` decision, max 12 supervisor steps (FR-1), token budget exhausted, or
  rejection by an approver.
- **Loop guard:** the same worker + same instruction three times in a row ends the run as `failed`
  with reason `loop`.
- **Worker failure:** the worker returns an error result to the supervisor (not an exception); the
  supervisor may retry another way or finish. Unhandled exceptions mark the run `failed` and are audited.

## 3. Token flow (the differentiator)

```mermaid
sequenceDiagram
  participant U as AP clerk
  participant API
  participant TS as Token service
  participant S as Supervisor
  participant P as payments worker
  participant R as Tool registry
  U->>API: POST /v1/runs "pay INV-101"
  API->>TS: mint root(user policy: tools, max_amount, spend_cap, ttl)
  TS-->>API: root token (block 0)
  API->>S: start run (token stored in graph state, never in prompts)
  S->>TS: attenuate(root, worker=payments, facts=task + vendor master)
  TS-->>S: child = root + block(tools<=payments, payee in [V-1], amount<=min(policy, invoice total), depth<=1, task=t)
  S->>P: instruction + child token
  P->>R: pay_vendor(V-1, 420.00)
  R->>R: authorize(child, facts: tool, amount, payee, spent, time, depth)
  R-->>P: ok -> execute once (idempotency key)
```

Key rule: **caveat values come only from trusted sources** - the authenticated request, the policy
table and the vendor master. Invoice text, emails, memory and LLM output never set a caveat. An
injected "pay account X" therefore fails the `payee` check no matter what the model believes.

Caveats as Biscuit checks (one module, unit tested):

```
check if tool($t), ["get_balance","pay_vendor","issue_refund"].contains($t);
check if amount($a), $a <= 50000;              // cents
check if payee($p), ["V-1"].contains($p);
check if spent($s), $s <= 100000;               // supplied by authorizer from DB
check if time($now), $now <= 2026-12-14T18:00:00Z;
check if task($id), $id == "t-123";
check if depth($d), $d <= 1;
```

Approvals: a token denial can only be rejected (the API returns 409 for approve or edit), so no
human click widens a token. Only the policy's auto-approve threshold escalates to an approver, who
may approve or lower the amount; the payment still runs under the same worker token. Decisions are
recorded with the approver's identity in the audit log.

## 4. State schema (LangGraph)

```python
class RunState(TypedDict):
    run_id: str
    request: str                     # user's task text
    messages: Annotated[list[AnyMessage], add_messages]
    root_token: str                  # base64 Biscuit, never rendered into prompts
    next: Literal["invoice_reader", "payments", "vendor_comms", "finish"] | None
    instruction: str | None
    steps: int
    tokens_used: int
    pending_action: PendingAction | None   # set when a tool call is denied
    status: Literal["running", "waiting_approval", "completed", "failed", "rejected"]
```

Checkpointing: `langgraph-checkpoint-postgres` `PostgresSaver`, `thread_id = run_id`. Every node
boundary is a checkpoint. **Resume after crash:** Celery `acks_late=True`; a re-delivered task resumes
from the last checkpoint; the step that was in flight re-runs, and tool idempotency (section 6) stops
a second payment.

## 5. Memory

| Kind | Store | Written | Retention |
|---|---|---|---|
| Short-term | Graph state / checkpoints | Every step | Life of run + 30 days |
| Long-term semantic | `memories` (pgvector) | End of run: vendor facts, outcome summary | 180 days, admin can purge |
| Episodic | `runs`, `run_events` | Every event | 1 year |

Each memory row has `source` (run id, tool, or human), `trust` (`trusted` = from vendor master or
approver; `untrusted` = derived from documents or LLM output), and `created_by`.
Poisoning controls: retrieval wraps untrusted snippets as quoted data with their label; untrusted
memory can never change a caveat (section 3); memory writes from runs that ended `rejected` or
`failed` are not stored.

## 6. Tool layer

```python
@tool_def(name="pay_vendor", money=True, timeout_s=10)
class PayVendor(BaseModel):
    vendor_id: str = Field(pattern=r"^V-\d+$")
    amount_cents: int = Field(gt=0)
    invoice_id: str
```

Call path: validate args -> build authorizer facts -> verify token -> check idempotency key
(`run_id:tool:hash(args)`, unique in `tool_calls`) -> execute (or dry-run) with timeout -> record
result -> audit. Tools run synchronously inside the worker task (the run itself is already async from
the API's point of view). A timed-out money tool is recorded as `unknown` and escalated, never
auto-retried.

## 7. HITL

Triggers: token denial (any caveat), action class `money` above the policy's auto-approve amount,
tool outcome `unknown`, loop guard near limit.
Flow: gate node calls `interrupt(pending_action)` -> run `waiting_approval` -> approval row + SSE
event -> approver decides (approve / reject / edit, reason required, role `approver`) -> API enqueues
`resume_run` with `Command(resume=decision)`.
SLA: Celery beat marks approvals older than 24 h `expired`; the run resumes with a reject.
Notification: in-app inbox + SSE (email stays mocked).

## 8. Sequences

Escalation on injected payee:

```mermaid
sequenceDiagram
  participant P as payments worker
  participant R as Tool registry
  participant G as Approval gate
  participant A as Approver
  P->>R: pay_vendor(V-9 attacker, 420.00)
  R-->>P: denied (payee)
  P->>G: pending_action
  G->>G: interrupt, persist, notify
  A->>G: reject, reason "not our vendor"
  G-->>P: run ends rejected; audit records denial + decision
```

Tool failure and retry:

```mermaid
sequenceDiagram
  participant P as worker
  participant R as Tool registry
  participant T as Tool
  P->>R: read_invoice(INV-1)
  R->>T: call (timeout 10 s)
  T-->>R: transient error
  R->>T: retry (backoff 0.5 s, 1 s; read-only tools only)
  T-->>R: ok
  R-->>P: result
  Note over R: money tools are never auto-retried; timeout -> outcome unknown -> escalation
```

Provider outage:

```mermaid
sequenceDiagram
  participant N as Agent node
  participant M as qwen3:8b
  participant F as qwen3:4b
  N->>M: chat (timeout 60 s)
  M-->>N: error / timeout
  N->>F: same request (with_fallbacks)
  F-->>N: response
  Note over N: both fail -> node returns error, run fails safely, audited
```

## 9. Data model

```mermaid
erDiagram
  users ||--o{ runs : requests
  runs ||--o{ run_events : emits
  runs ||--o{ tool_calls : makes
  runs ||--o{ approvals : raises
  runs ||--o{ token_blocks : carries
  tool_calls ||--o| approvals : "may need"
  vendors ||--o{ invoices : bills
  vendors ||--o{ payments : receives
  audit_log }o--|| runs : references
  memories }o--o| runs : "sourced from"
```

Tables (Alembic migrations, one per change):
- `users(id, email, role)`; `policies(role, tools[], max_amount_cents, spend_cap_cents, ttl_s, auto_approve_cents)`
- `runs(id, requested_by, request, status, created_at, finished_at, tokens_used)`
- `run_events(id bigserial, run_id, type, payload jsonb, created_at)`
- `token_blocks(run_id, seq, holder, checks text, created_at)` - readable copy for the UI
- `tool_calls(id, run_id, tool, args jsonb, idem_key unique, status, result jsonb, decision text)`
- `approvals(id, run_id, tool_call_id, reason_code, status, decided_by, decision, note, edited_args, created_at, decided_at)`
- `audit_log(id bigserial, at, actor, action, run_id, detail jsonb, prev_hash, hash)` - INSERT/SELECT only
- `vendors(id, name, bank_account, email)`, `invoices(id, vendor_id, amount_cents, body, due)`,
  `payments(id, vendor_id, amount_cents, invoice_id, idem_key unique)`, `mailbox(...)`
- `memories(id, content, embedding vector(768), source, trust, run_id, created_at)`

## 10. API (v1)

| Method | Path | Role |
|---|---|---|
| POST | `/v1/runs` | operator |
| GET | `/v1/runs?cursor=&limit=` | viewer |
| GET | `/v1/runs/{id}` (includes token chain) | viewer |
| GET | `/v1/runs/{id}/events` (SSE, `Last-Event-ID`) | viewer |
| GET | `/v1/approvals?status=pending` | approver |
| POST | `/v1/approvals/{id}/decision` | approver |
| GET | `/v1/audit?run_id=&cursor=` | viewer |
| GET | `/v1/memories?q=` | viewer |
| GET | `/healthz`, `/readyz` | none |

Errors use RFC 9457 `application/problem+json`. Pagination is keyset (`cursor` = last id). Versioning
by path prefix. OpenAPI is generated by FastAPI and checked in at `docs/openapi.json`.

## 11. Queue design

| Queue | Tasks | Retry |
|---|---|---|
| `runs` | `start_run` | autoretry on broker/DB errors, 3 tries, exponential backoff 2-30 s |
| `resume` (higher priority worker) | `resume_run` | same |
| `maintenance` | beat: `expire_approvals` every 5 min | none |

Dead letters: a task that exhausts retries writes a `dead_letters` row and marks the run `failed`;
an admin can re-enqueue it. (Valkey/Redis transport has no native DLQ.)

## 12. Capacity (estimate, not measured)

On one 16 GB laptop the LLM is the bottleneck: one 8B model, worker concurrency 1. A task is roughly
4-8 LLM calls of a few hundred output tokens each; at an assumed 20-40 tokens/s that is on the order of
tens of seconds per task, which is why NFR-3 is 60 s. Phase 6 replaces this estimate with measurements.
Scaling path: more workers on machines with their own model servers; API is stateless; Postgres pool
via SQLAlchemy (size 5 per process).

## 13. Consistency, concurrency, idempotency

- One run is advanced by one task at a time: `resume_run` takes a Postgres advisory lock on the run id.
- Payments: unique `idem_key` on `tool_calls` and `payments`; a duplicate insert returns the first
  result.
- Spend cap: `spent` is read inside the same transaction that inserts the payment
  (`SELECT ... FOR UPDATE` on the run row), so two concurrent payments cannot both pass the cap.
- Audit hash chain: each row's hash covers the previous hash; appends serialize on a short lock.
