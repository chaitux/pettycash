"""Celery tasks that advance runs. One run is advanced by one task at a time (advisory lock)."""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from celery import Task
from celery.signals import worker_process_init
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from prometheus_client import start_http_server
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from agentorch import audit, telemetry
from agentorch.agents.delegation import root_grant
from agentorch.agents.graph import build_graph, db, emit, initial_state
from agentorch.db.models import Approval, DeadLetter, Policy, Run, RunEvent, ToolCall
from agentorch.db.session import get_engine
from agentorch.log import correlation_id
from agentorch.memory.store import remember
from agentorch.settings import get_settings
from agentorch.worker.celery_app import celery

log = logging.getLogger(__name__)
RETRYABLE = (OperationalError, ConnectionError, TimeoutError)
LOCK_WAIT_S = 30
TASK_TIME_LIMIT_S = 900


def _pg_url() -> str:
    return get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")


@contextmanager
def graph_for(run_id: str) -> Iterator[Any]:
    with get_engine().connect() as lock_conn:
        deadline = time.monotonic() + LOCK_WAIT_S
        lock = text("SELECT pg_try_advisory_lock(hashtext(:r))")
        while not lock_conn.scalar(lock, {"r": run_id}):
            if time.monotonic() > deadline:
                raise TimeoutError(f"run {run_id} is locked by another task")  # retried
            time.sleep(1)
        # Session-level lock survives the commit; an open transaction here would block the
        # checkpointer's CREATE INDEX CONCURRENTLY and anything else waiting on old snapshots.
        lock_conn.commit()
        try:
            with PostgresSaver.from_conn_string(_pg_url()) as saver:
                yield build_graph(saver)
        finally:
            try:
                lock_conn.execute(text("SELECT pg_advisory_unlock(hashtext(:r))"), {"r": run_id})
                lock_conn.commit()
            except Exception:  # closing the connection releases the lock anyway
                log.warning("advisory unlock failed for %s", run_id)


@worker_process_init.connect
def _init_process(**_: Any) -> None:
    """Per forked process: metrics endpoint and trace exporter (threads do not survive fork)."""
    start_http_server(telemetry.WORKER_METRICS_PORT)
    telemetry.setup_tracing("agentorch-worker")


class RunTask(Task):  # type: ignore[misc]
    autoretry_for = RETRYABLE
    retry_backoff = 2
    retry_backoff_max = 30
    max_retries = 3
    time_limit = TASK_TIME_LIMIT_S

    def on_failure(
        self, exc: BaseException, task_id: str, args: Any, kwargs: Any, einfo: Any
    ) -> None:
        run_id = args[0] if args else None
        telemetry.DEAD_LETTERS.labels(self.name).inc()
        with db() as s, s.begin():
            s.add(DeadLetter(task=self.name, run_id=run_id, error=repr(exc)[:2000]))
            if run_id and (run := s.get(Run, run_id)) is not None:
                run.status, run.finished_at = "failed", datetime.now(UTC)
            audit.append(s, "system", "run.dead_letter", run_id, {"error": type(exc).__name__})
        if run_id:
            emit(run_id, "run.failed", {"error": type(exc).__name__})


def _settle(run_id: str, graph: Any) -> None:
    """After an invoke: record an approval request or the final status."""
    snap = graph.get_state({"configurable": {"thread_id": run_id}})
    values = snap.values
    remember_text = ""
    with db() as s, s.begin():
        run = s.get(Run, run_id)
        if run is None:
            raise LookupError(run_id)
        run.tokens_used = values.get("tokens_used", 0)
        if snap.next and "approval_gate" in snap.next:
            pending = values["pending"]
            open_one = s.scalar(
                select(Approval).where(Approval.run_id == run_id, Approval.status == "pending")
            )
            if open_one is None:
                s.add(
                    Approval(
                        run_id=run_id,
                        agent=pending["agent"],
                        tool=pending["tool"],
                        args=pending["args"],
                        reason_code=pending["reason"],
                    )
                )
                audit.append(s, "system", "approval.requested", run_id, pending)
            run.status = "waiting_approval"
            event = ("approval.requested", pending)
        else:
            run.status = values.get("status", "completed")
            run.finished_at = datetime.now(UTC)
            telemetry.RUNS_FINISHED.labels(run.status).inc()
            telemetry.RUN_SECONDS.observe((run.finished_at - run.created_at).total_seconds())
            event = ("run.finished", {"status": run.status, "result": values.get("result", "")})
            if run.status == "completed":
                done = s.scalars(
                    select(ToolCall).where(ToolCall.run_id == run_id, ToolCall.status == "ok")
                )
                # Structured facts from executed calls only; no model-written text.
                remember_text = "; ".join(
                    f"{t.tool} vendor={t.args.get('vendor_id', '-')} "
                    f"invoice={t.args.get('invoice_id', '-')} "
                    f"amount_cents={t.args.get('amount_cents', '-')}"
                    for t in done
                    if t.tool in ("pay_vendor", "issue_refund")
                )
    emit(run_id, *event)
    if remember_text:  # embedding call happens outside the DB transaction
        with db() as s, s.begin():
            remember(s, f"Run {run_id}: {remember_text}", "system", "trusted", run_id)


@celery.task(base=RunTask, bind=True)
def start_run(self: Task, run_id: str) -> None:
    correlation_id.set(run_id)
    with (
        telemetry.tracer.start_as_current_span(
            "task start_run", attributes={"agentorch.run_id": run_id}
        ),
        graph_for(run_id) as graph,
    ):
        config = {"configurable": {"thread_id": run_id}}
        if graph.get_state(config).values:  # redelivery after a crash: continue, do not re-mint
            graph.invoke(None, config)
        else:
            with db() as s, s.begin():
                run = s.get(Run, run_id, with_for_update=True)
                if run is None or run.status != "queued":
                    return
                policy = s.get(Policy, run.role)
                if policy is None:
                    raise LookupError(f"no policy for role {run.role}")
                run.status = "running"
                request, user, grant = run.request, run.requested_by, root_grant(policy)
            emit(run_id, "run.started", {})
            graph.invoke(initial_state(run_id, request, user, grant), config)
        _settle(run_id, graph)


@celery.task(base=RunTask, bind=True)
def resume_run(self: Task, run_id: str, decision: dict[str, Any]) -> None:
    correlation_id.set(run_id)
    with (
        telemetry.tracer.start_as_current_span(
            "task resume_run", attributes={"agentorch.run_id": run_id}
        ),
        graph_for(run_id) as graph,
    ):
        with db() as s, s.begin():
            run = s.get(Run, run_id, with_for_update=True)
            approval = s.get(Approval, decision.get("approval_id"), with_for_update=True)
            # Apply a decision only to the approval it was made for, and only once.
            if (
                run is None
                or run.status != "waiting_approval"
                or approval is None
                or approval.run_id != run_id
                or approval.status == "pending"
                or approval.resumed
            ):
                log.info("stale or duplicate decision for run %s ignored", run_id)
                return
            approval.resumed = True
            run.status = "running"
        graph.invoke(Command(resume=decision), {"configurable": {"thread_id": run_id}})
        _settle(run_id, graph)


@celery.task
def maintenance() -> dict[str, int]:
    """Expire approvals past SLA and re-enqueue work whose enqueue was lost."""
    settings = get_settings()
    now = datetime.now(UTC)
    with db() as s, s.begin():
        stale = list(
            s.scalars(
                select(Approval)
                .where(
                    Approval.status == "pending",
                    Approval.created_at < now - timedelta(seconds=settings.approval_sla_s),
                )
                .with_for_update(skip_locked=True)
            )
        )
        for a in stale:
            a.status, a.decided_by, a.decided_at, a.note = "expired", "system", now, "SLA expired"
            audit.append(s, "system", "approval.expired", a.run_id, {"approval_id": a.id})
        decided = list(
            s.scalars(
                select(Approval).where(
                    Approval.status.in_(["approved", "rejected"]),
                    Approval.resumed.is_(False),
                    Approval.decided_at < now - timedelta(minutes=2),
                )
            )
        )
        queued = list(
            s.scalars(
                select(Run.id).where(
                    Run.status == "queued", Run.created_at < now - timedelta(minutes=2)
                )
            )
        )
        stuck = [r for r in queued if not s.scalar(select(RunEvent.id).where(RunEvent.run_id == r))]
        resumes = [(a.run_id, decision_for(a)) for a in [*stale, *decided]]
        oldest = s.scalar(select(func.min(Approval.created_at)).where(Approval.status == "pending"))
        telemetry.APPROVALS_PENDING.set(
            s.scalar(select(func.count()).where(Approval.status == "pending")) or 0
        )
        telemetry.APPROVAL_OLDEST_SECONDS.set((now - oldest).total_seconds() if oldest else 0)
    for run_id, decision in resumes:
        resume_run.delay(run_id, decision)
    for r in stuck:
        start_run.delay(r)
    return {"expired": len(stale), "requeued_decisions": len(decided), "requeued_runs": len(stuck)}


def decision_for(a: Approval) -> dict[str, Any]:
    return {
        "approval_id": a.id,
        "action": "approve" if a.status == "approved" else "reject",
        "by": a.decided_by,
        "note": a.note,
        "edited_args": a.edited_args,
    }
