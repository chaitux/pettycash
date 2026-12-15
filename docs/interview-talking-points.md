# Interview talking points: the hardest trade-offs

1. **Enforce in code, not in the model.** Guardrail prompts and injection classifiers are
   probabilistic, and adaptive attackers get past them
   ([arXiv 2510.09023](https://arxiv.org/abs/2510.09023)). A token check at the tool boundary is
   deterministic. Cost: the tokens only limit what is possible; they cannot judge intent.

2. **Biscuit over JWT, Macaroons or a policy server.** JWT per hop needs a server round trip and
   custom "is this narrower" code; Macaroons use HMAC, so every verifier holds the minting secret.
   Biscuit gives offline, append-only, public-key attenuation. Cost: a pre-1.0 library and a little
   Datalog, kept in one module ([ADR-0004](adr/0004-token-format-biscuit.md)).

3. **Where caveat values come from.** If the LLM could choose the payee, the token would protect
   nothing. Values come from the authenticated request, the policy table and the invoice and vendor
   records. The supervisor (an LLM) picks *which* worker runs; deterministic code writes *what* it
   may do.

4. **Approvers cannot override a token denial.** An "approve anyway" button turns every injection
   into a social-engineering prompt for a tired human. Denials are reject-only; humans only lift the
   auto-approve threshold, and can only lower an amount. Cost: a legitimate edge case needs a new
   request.

5. **A $0 local model.** qwen3:8b on a laptop keeps the project free and private, but it is slower
   (p95 41 s per task) and makes its own mistakes (6/18 benign failures, the same with or without
   tokens). The provider layer keeps paid models one config switch away
   ([ADR-0006](adr/0006-llm-provider-layer.md)).

6. **Honest evals.** The live model ignored every injection, so tokens on and off looked identical.
   Rather than tune attacks until they worked, I added a deterministic "fully fooled worker" mode:
   it shows the containment property directly (0/6 vs 6/6) and runs in CI on every push. The live
   suite is still reported, including what it cannot show ([05-evals.md](05-evals.md)).

7. **Exactly-once money moves across crashes.** LangGraph checkpoints plus Celery retries can replay
   a step. Payments carry an idempotency key (`pay:<invoice>`) and an invoice can be paid only once; a test kills the worker after payment and resumes with exactly one payment.

8. **One Postgres instead of a database zoo.** Checkpoints, runs, audit, ledger and vector memory
   in one Postgres with pgvector means real transactions across them and one backup
   ([ADR-0005](adr/0005-pgvector-over-chromadb.md)). Cost: not tuned for very large vector sets.

9. **Memory poisoning.** Memory that stores whatever an agent read becomes a delayed injection.
   Rows carry provenance and trust labels, and recall returns trusted rows only. Cost: the agent
   remembers less.

10. **Tamper evidence without a ledger service.** The audit log is hash-chained, and the app's
    database role cannot UPDATE, DELETE or TRUNCATE it (tested). Cost: a database superuser could
    still rewrite it; exporting the chain head elsewhere would close that.
