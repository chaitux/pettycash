"""Celery tasks that advance runs. One run is advanced by one task at a time (advisory lock)."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from celery import Task
from celery.signals import worker_process_init
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from agentorch import audit
from agentorch.agents.delegation import root_grant
from agentorch.agents.graph import build_graph, db, emit, initial_state
from agentorch.db.models import Approval, DeadLetter, Policy, Run, ToolCall
from agentorch.db.session import get_engine
from agentorch.log import correlation_id
from agentorch.memory.store import remember
from agentorch.settings import get_settings
from agentorch.worker.celery_app import celery

log = logging.getLogger(__name__)
RETRYABLE = (OperationalError, ConnectionError, TimeoutError)


def _pg_url() -> str:
    return get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")


@contextmanager
def graph_for(run_id: str) -> Iterator[Any]:
    with get_engine().connect() as lock_conn:
        lock_conn.execute(text("SELECT pg_advisory_lock(hashtext(:r))"), {"r": run_id})
        # Session-level lock survives the commit; an open transaction here would block the
        # checkpointer's CREATE INDEX CONCURRENTLY and anything else waiting on old snapshots.
        lock_conn.commit()
        try:
            with PostgresSaver.from_conn_string(_pg_url()) as saver:
                yield build_graph(saver)
        finally:
            lock_conn.execute(text("SELECT pg_advisory_unlock(hashtext(:r))"), {"r": run_id})
            lock_conn.commit()


@worker_process_init.connect
def _setup_checkpointer(**_: Any) -> None:
    with PostgresSaver.from_conn_string(_pg_url()) as saver:
        saver.setup()


class RunTask(Task):  # type: ignore[misc]
    autoretry_for = RETRYABLE
    retry_backoff = 2
    retry_backoff_max = 30
    max_retries = 3

    def on_failure(
        self, exc: BaseException, task_id: str, args: Any, kwargs: Any, einfo: Any
    ) -> None:
        run_id = args[0] if args else None
        with db() as s, s.begin():
            s.add(DeadLetter(task=self.name, run_id=run_id, error=repr(exc)[:2000]))
            if run_id and (run := s.get(Run, run_id)) is not None:
                run.status, run.finished_at = "failed", datetime.now(UTC)
            audit.append(s, "system", "run.dead_letter", run_id, {"error": type(exc).__name__})
        if run_id:
            emit(run_id, "run.failed", {"error": type(exc).__name__})


def _settle(run_id: str, graph: Any) -> None:
    """After an invoke: record an approval request or the final status."""
    config = {"configurable": {"thread_id": run_id}}
    snap = graph.get_state(config)
    values = snap.values
    with db() as s, s.begin():
        run = s.get(Run, run_id)
        assert run is not None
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
            event = ("run.finished", {"status": run.status, "result": values.get("result", "")})
            if run.status == "completed":
                done = s.scalars(
                    select(ToolCall).where(ToolCall.run_id == run_id, ToolCall.status == "ok")
                )
                facts = "; ".join(
                    f"{t.tool} {t.args}"
                    for t in done
                    if t.tool in ("pay_vendor", "issue_refund", "send_email")
                )
                if facts:  # built from executed tool calls, not model text
                    remember(s, f"Run {run_id}: {facts}", "system", "trusted", run_id)
    emit(run_id, *event)


@celery.task(base=RunTask, bind=True)
def start_run(self: Task, run_id: str) -> None:
    correlation_id.set(run_id)
    with db() as s:
        run = s.get(Run, run_id)
        assert run is not None
        policy = s.get(Policy, run.role)
        if policy is None:
            raise ValueError(f"no policy for role {run.role}")
        state = initial_state(run_id, run.request, run.requested_by, root_grant(policy))
    with db() as s, s.begin():
        s.get(Run, run_id).status = "running"  # type: ignore[union-attr]
    emit(run_id, "run.started", {})
    with graph_for(run_id) as graph:
        config = {"configurable": {"thread_id": run_id}}
        # On redelivery after a crash, continue from the checkpoint instead of restarting.
        resume = graph.get_state(config).values
        graph.invoke(None if resume else state, config)
        _settle(run_id, graph)


@celery.task(base=RunTask, bind=True)
def resume_run(self: Task, run_id: str, decision: dict[str, Any]) -> None:
    correlation_id.set(run_id)
    with db() as s, s.begin():
        s.get(Run, run_id).status = "running"  # type: ignore[union-attr]
    with graph_for(run_id) as graph:
        graph.invoke(Command(resume=decision), {"configurable": {"thread_id": run_id}})
        _settle(run_id, graph)


@celery.task
def expire_approvals() -> int:
    cutoff = datetime.now(UTC) - timedelta(seconds=get_settings().approval_sla_s)
    with db() as s, s.begin():
        stale = list(
            s.scalars(
                select(Approval).where(Approval.status == "pending", Approval.created_at < cutoff)
            )
        )
        for a in stale:
            a.status, a.decided_by, a.decided_at = "expired", "system", func.now()
            audit.append(s, "system", "approval.expired", a.run_id, {"approval_id": a.id})
    for a in stale:
        resume_run.delay(a.run_id, {"action": "reject", "by": "system", "note": "SLA expired"})
    return len(stale)
