# Alert runbook

Dashboards: Grafana http://localhost:3000 (dashboard "agentorch"), Prometheus http://localhost:9090,
traces in Langfuse http://localhost:3001 (search by `agentorch.run_id`). Start them with `make up-obs`.
All money in this system is simulated; these steps never touch a real account.

## TokenDenialSpike
More than 5 tool calls denied by a delegation-token caveat in 10 minutes.
- Meaning: agents keep trying actions outside their task. Either injected content is steering them
  (attack wave) or a policy or scope rule is too tight after a change.
- Check: Grafana "Token denials by caveat". `payee`/`invoice`/`recipient` spikes point at injection;
  `amount`/`spent`/`tool` spikes after a deploy point at a policy or delegation change.
- Check the runs: `GET /v1/runs` then each run's tool calls (`denied_by`) and the source documents
  the workers read (invoice bodies, inbound mail).
- Act: the denials already stopped the actions; reject their approvals. If one vendor or mailbox is
  the source, quarantine those documents. If it was a policy change, roll it back.

## DeadLetters
A run task failed after all retries and was written to `dead_letters`.
- Check: `docker compose logs worker`, the `dead_letters` table (`error` column), and the trace of
  the run in Langfuse.
- Common causes: Ollama down or out of memory (LLM span errors), Postgres unavailable, a bug.
- Act: fix the cause, then re-queue: set the run back to `queued` only if it has no checkpoint;
  otherwise re-send `start_run` (it resumes from the checkpoint and is idempotent per tool call).

## ApprovalBacklog
The oldest pending approval is older than 4 hours (approvals expire after 24 hours).
- Check: UI Approvals inbox; `agentorch_approvals_pending`.
- Act: ask an approver to decide. Expired approvals are rejected automatically by the maintenance
  task; nothing executes without a decision.

## ApiErrorRate
More than 5% of API requests return 5xx for 5 minutes.
- Check: `docker compose logs api` (JSON logs carry the request id), `/readyz` (Postgres and Valkey).
- Act: restore the failing dependency; restart `api` if it is wedged.

## ApiLatencyHigh
API p95 above 100 ms for 10 minutes (NFR-7), excluding the SSE stream.
- Check: "API p95 by route" panel; Postgres load (`pg_stat_activity`); whether a load test is running.
- Act: find the slow route; add an index or reduce page size. Baseline: p95 13.4 ms at 20 rps.

## LlmLatencyHigh
LLM call p95 above 10 s for 15 minutes.
- Check: `ollama ps` (is the model loaded on the GPU, or spilling to CPU?), host memory pressure,
  "LLM call p95 by node" panel.
- Act: close other heavy apps, or switch `AO_MODEL_PRIMARY` to `qwen3:4b`. Baseline supervisor
  decision p95 is about 5 s on the dev machine.

## TargetDown
Prometheus cannot scrape `api`, `worker`, `maintenance` or `otel-collector` for 2 minutes.
- Check: `docker compose ps`; the container's logs.
- Act: `docker compose up -d <service>`. Worker metrics live in the forked worker process on 9101.
