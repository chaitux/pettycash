# ADR 0003 - Runtime architecture: graph runs inside Celery workers

Status: accepted (2026-12-14)

## Context
A run takes tens of seconds to minutes (local LLM calls) and can pause for hours waiting on an
approver. It must survive process restarts (FR-8, US-7) without repeating payments.

## Options
**A. Graph runs in the API process** (FastAPI background task).
Simple, one process. A deploy or crash kills in-flight runs; long LLM calls compete with request
handling; scaling API means scaling LLM concurrency.

**B. Graph runs in Celery workers; API enqueues and streams** (chosen).
API stays fast and stateless. Each run step is a Celery task that loads the LangGraph checkpoint from
Postgres, advances the graph, and publishes events to Valkey pub/sub; the API relays them as SSE.
Approvals enqueue a resume task. `acks_late` + checkpoints give crash recovery. Costs one more process
type and broker hop.

**C. Durable execution engine (Temporal / DBOS).**
Strongest replay semantics, but Temporal adds a server, a second persistence model next to LangGraph
checkpoints, and a large learning surface; it duplicates what LangGraph checkpointing already does.

## Decision
B. It matches the baseline stack, keeps one source of truth for run state (LangGraph checkpoints in
Postgres), and isolates slow LLM work from the API.

## Consequences
- Worker concurrency is the LLM concurrency knob (default 1 on a 16 GB laptop).
- Tool idempotency is enforced in our DB (`tool_calls` unique key), because a re-delivered Celery task
  may re-run the last graph step.
- SSE clients reconnect with `Last-Event-ID`; events are also persisted so a reconnect can replay.
