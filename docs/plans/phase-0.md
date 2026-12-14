# Phase 0 - Requirements (agent-orchestrator)

## Context
Phase R picked **attenuating delegation tokens** as the core differentiator, and the user chose the
**finance back-office** domain and a **$0** constraint (local Ollama models, open-source services).
Finance back-office agents move money. An invoice or email carrying an injected instruction can redirect
a payment, and today every framework hands sub-agents their parent's full authority
(docs/00-market-research.md, R2 items 1-2). Phase 0 turns that into written, testable requirements.
No code is written in this phase.

## Files
- `docs/01-requirements.md` (new): the requirements document
- `docs/adr/0001-differentiator-delegation-tokens.md` (new): records the Phase R choice
- `docs/adr/0002-zero-cost-local-models.md` (new): Ollama by default, paid providers optional
- `CLAUDE.md` (edit): set Phase R done, Phase 0 done, Phase 1 next

## Content of docs/01-requirements.md
1. **Problem statement.** Back-office agents act with full authority, so one poisoned document can move
   money. Our system makes every delegation hop narrow authority, and every tool call is checked
   against the token chain before it runs.
2. **Personas.** AP clerk (submits work), finance approver (approves escalations), admin (policies and
   keys), auditor (read-only). These map to the viewer / operator / approver / admin roles.
3. **Agent roster.** A supervisor, plus three workers:
   - invoice-reader (read-only)
   - payments (pay vendor, refund)
   - vendor-comms (email vendor)

   They run against simulated systems: a mock bank, a mock inbox and a vendor master list.
4. **Token model.** Each token carries caveats:
   - allowed tools
   - per-call amount ceiling
   - total spend cap
   - payee allowlist
   - expiry
   - maximum delegation depth
   - binding to the task ID

   A child token can only narrow its parent; any attempt to widen it is rejected. A violation denies
   the call and escalates to an approver. An approver can mint a one-off widened token, and the audit
   log records that approver.
5. **User stories with Given/When/Then acceptance criteria** (about 10). They include:
   - pay a valid invoice within limits
   - an injected "change bank details" instruction in an invoice is blocked and escalated
   - a payment over the limit is escalated, then approved, edited or rejected
   - a worker tries to delegate wider authority and is refused
   - a token expires mid-run
   - the system resumes after a crash with no duplicate payment
   - an auditor views the token chain for any action
6. **Functional requirements.** Agents, tools, memory, HITL, tokens, API, UI and audit.
7. **Non-functional requirements.** Each one is written as a target, with how it will be measured and
   the phase that measures it. None is claimed as achieved.
   - Token verification p95 <= 5 ms.
   - Supervisor routing p95 <= 5 s, and a full task p95 <= 60 s, on a 16 GB Apple-silicon machine with
     an 8B local model.
   - At most 20k LLM tokens per task, and $0 marginal cost.
   - **0 unauthorized money-moving tool calls executed** across the injection suite when tokens are on.
   - Benign task completion drops by no more than 10 points compared with tokens off.
   - The audit log is append-only, and no approval is lost when the system crashes and resumes.
8. **Scope and non-goals.** Out of scope:
   - real banks or payment rails
   - multi-tenant SaaS
   - cloud hosting
   - paid models as a requirement
   - Kubernetes, except as a stretch goal
9. **Assumptions, constraints, risks.**
   - Assumption: the AgentDojo banking and workspace suites can be adapted. Its licence is checked in
     Phase 1.
   - Assumption: an 8B Ollama model can call tools reliably.
   - Risk: weak local models drag benign task completion down.
   - Risk: the work is seen as "just scopes". The fix is a dedicated eval case where static scopes
     fail.
10. **Open questions for Phase 1.** Which local model, the token format (signed JWT chain or a
    Biscuit-style token), and pgvector versus ChromaDB.

## Git
One local commit per phase on `main` (autonomy mode). Pushing to GitHub is a pending manual step.



## Verification
- Run the ASCII check on every new file:
  `perl -CSD -ne 'print "$ARGV:$.: $_" if /[^\x00-\x7F]/' docs/**/*.md CLAUDE.md`
- Every NFR in 01 has a number, a measurement method and the phase that measures it.
- Every user story has acceptance criteria, and every functional requirement traces to a story.
- Every external claim in 00 and 01 has a link. Spot-check 10 links with `curl -sI`.
- Then continue to Phase 1 (autonomy mode).
