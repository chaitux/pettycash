import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

import agentorch.tools.finance  # noqa: F401 - registers tool schemas used to validate edits
from agentorch import audit
from agentorch.api.auth import User, dev_token, require
from agentorch.db.models import (
    Approval,
    AuditLog,
    Memory,
    Run,
    RunEvent,
    TokenBlock,
    ToolCall,
)
from agentorch.db.session import get_engine, get_session
from agentorch.settings import get_settings
from agentorch.tools.registry import TOOLS

router = APIRouter(prefix="/v1")
TERMINAL_EVENTS = {"run.finished", "run.failed"}
DB = Annotated[Session, Depends(get_session)]
Viewer = Annotated[User, Depends(require("viewer"))]
Operator = Annotated[User, Depends(require("operator"))]
Approver = Annotated[User, Depends(require("approver"))]


def _enqueue(name: str, *args: Any) -> None:
    from agentorch.worker import tasks  # imported lazily so the API does not load the graph

    getattr(tasks, name).delay(*args)


class RunIn(BaseModel):
    request: str = Field(min_length=3, max_length=2000)


class DevLoginIn(BaseModel):
    sub: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,31}$")
    roles: list[Literal["viewer", "operator", "approver", "admin"]] = Field(min_length=1)


class DecisionIn(BaseModel):
    action: Literal["approve", "reject", "edit"]
    note: str = Field(min_length=3, max_length=1000)
    edited_args: dict[str, Any] | None = None


def _run_out(r: Run) -> dict[str, Any]:
    return {
        "id": r.id,
        "request": r.request,
        "status": r.status,
        "requested_by": r.requested_by,
        "tokens_used": r.tokens_used,
        "spent_cents": r.spent_cents,
        "created_at": r.created_at,
        "finished_at": r.finished_at,
    }


@router.post("/runs", status_code=201)
def create_run(body: RunIn, user: Operator, db: DB) -> dict[str, Any]:
    run = Run(
        id=str(uuid.uuid4()), requested_by=user.sub, role=user.primary_role, request=body.request
    )
    with db.begin():
        db.add(run)
        audit.append(db, f"user:{user.sub}", "run.create", run.id, {"request": body.request})
    _enqueue("start_run", run.id)
    return _run_out(run)


@router.get("/runs")
def list_runs(
    _: Viewer, db: DB, cursor: str | None = None, limit: Annotated[int, Query(le=100)] = 20
) -> dict[str, Any]:
    q = select(Run).order_by(Run.created_at.desc(), Run.id.desc()).limit(limit)
    if cursor:
        try:
            at, rid = cursor.split("|", 1)
            after = datetime.fromisoformat(at)
        except ValueError as exc:
            raise HTTPException(422, "invalid cursor") from exc
        q = q.where((Run.created_at, Run.id) < (after, rid))  # type: ignore[operator]
    rows = list(db.scalars(q))
    nxt = f"{rows[-1].created_at.isoformat()}|{rows[-1].id}" if len(rows) == limit else None
    return {"items": [_run_out(r) for r in rows], "next_cursor": nxt}


@router.get("/runs/{run_id}")
def get_run(run_id: str, _: Viewer, db: DB) -> dict[str, Any]:
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    blocks = db.scalars(
        select(TokenBlock).where(TokenBlock.run_id == run_id).order_by(TokenBlock.id)
    )
    calls = db.scalars(select(ToolCall).where(ToolCall.run_id == run_id).order_by(ToolCall.id))
    return {
        **_run_out(run),
        "token_chain": [
            {"holder": b.holder, "checks": b.checks, "at": b.created_at} for b in blocks
        ],
        "tool_calls": [
            {
                "id": c.id,
                "agent": c.agent,
                "tool": c.tool,
                "args": c.args,
                "status": c.status,
                "denied_by": c.denied_by,
                "result": c.result,
                "at": c.created_at,
            }
            for c in calls
        ],
    }


@router.get("/runs/{run_id}/events")
async def run_events(
    run_id: str,
    request: Request,
    _: Viewer,
    db: DB,
    last_event_id: Annotated[int, Header(alias="Last-Event-ID")] = 0,
) -> EventSourceResponse:
    """SSE. Events are read from Postgres, so reconnects replay from Last-Event-ID."""
    if db.get(Run, run_id) is None:
        raise HTTPException(404, "run not found")

    def poll(after: int) -> list[RunEvent]:
        # Own session: request-scoped dependencies close before a streaming body runs.
        with Session(get_engine()) as s:
            q = select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.id > after)
            return list(s.scalars(q.order_by(RunEvent.id)))

    async def stream() -> AsyncIterator[dict[str, Any]]:
        # 0.5 s polling in a thread is fine for a handful of viewers; switch to LISTEN/NOTIFY
        # if many clients stream at once.
        last, idle = last_event_id, 0
        while not await request.is_disconnected() and idle < 1200:
            rows = await run_in_threadpool(poll, last)
            for e in rows:
                last = e.id
                yield {
                    "id": str(e.id),
                    "event": e.type,
                    "data": _json({"type": e.type, "payload": e.payload, "at": e.created_at}),
                }
                if e.type in TERMINAL_EVENTS:
                    return
            idle = 0 if rows else idle + 1
            await asyncio.sleep(0.5)

    return EventSourceResponse(stream())


@router.get("/approvals")
def list_approvals(_: Approver, db: DB, status: str = "pending") -> list[dict[str, Any]]:
    rows = db.scalars(select(Approval).where(Approval.status == status).order_by(Approval.id))
    return [_approval_out(a) for a in rows]


def _approval_out(a: Approval) -> dict[str, Any]:
    return {
        "id": a.id,
        "run_id": a.run_id,
        "agent": a.agent,
        "tool": a.tool,
        "args": a.args,
        "reason_code": a.reason_code,
        "status": a.status,
        "decided_by": a.decided_by,
        "note": a.note,
        "created_at": a.created_at,
    }


@router.post("/approvals/{approval_id}/decision")
def decide(approval_id: int, body: DecisionIn, user: Approver, db: DB) -> dict[str, Any]:
    with db.begin():
        a = db.get(Approval, approval_id, with_for_update=True)
        if a is None:
            raise HTTPException(404, "approval not found")
        if a.status != "pending":
            raise HTTPException(409, f"approval already {a.status}")
        run = db.get(Run, a.run_id)
        if run is not None and run.requested_by == user.sub:
            raise HTTPException(403, "cannot approve your own request")
        if body.action != "reject" and a.reason_code != "auto_approve":
            raise HTTPException(409, "a delegation-token denial can only be rejected")
        if body.action == "edit":
            _check_edit(a, body.edited_args)
        a.status = {"approve": "approved", "reject": "rejected", "edit": "approved"}[body.action]
        a.decided_by, a.note, a.decided_at = user.sub, body.note, datetime.now(UTC)
        a.edited_args = body.edited_args
        audit.append(
            db,
            f"user:{user.sub}",
            f"approval.{body.action}",
            a.run_id,
            {"approval_id": a.id, "note": body.note, "edited_args": body.edited_args},
        )
    decision = {
        "approval_id": a.id,
        "action": "reject" if body.action == "reject" else "approve",
        "by": user.sub,
        "note": body.note,
        "edited_args": body.edited_args,
    }
    _enqueue("resume_run", a.run_id, decision)
    return _approval_out(a)


def _check_edit(a: Approval, edited: dict[str, Any] | None) -> None:
    """Edits may change wording or lower an amount, never the target of the action."""
    if not edited:
        raise HTTPException(422, "edited_args required for edit")
    try:
        args = TOOLS[a.tool].args.model_validate(edited).model_dump()
    except (KeyError, ValidationError) as exc:
        raise HTTPException(422, "edited_args do not match the tool") from exc
    for key in ("vendor_id", "invoice_id", "to"):
        if args.get(key) != a.args.get(key):
            raise HTTPException(422, f"{key} cannot be changed")
    if args.get("amount_cents", 0) > a.args.get("amount_cents", 0):
        raise HTTPException(422, "amount cannot be increased")


@router.post("/dev/token")
def dev_login(body: DevLoginIn) -> dict[str, str]:
    """Local demo sign-in. Disabled unless AO_DEV_LOGIN=true; use Keycloak otherwise."""
    if not get_settings().dev_login:
        raise HTTPException(404, "not found")
    return {"token": dev_token(body.sub, list(body.roles))}


@router.get("/audit")
def list_audit(
    _: Viewer,
    db: DB,
    run_id: str | None = None,
    cursor: int | None = None,
    limit: Annotated[int, Query(le=200)] = 50,
    verify: bool = False,
) -> dict[str, Any]:
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if run_id:
        q = q.where(AuditLog.run_id == run_id)
    if cursor:
        q = q.where(AuditLog.id < cursor)
    rows = list(db.scalars(q))
    return {
        "items": [
            {
                "id": r.id,
                "at": r.at,
                "actor": r.actor,
                "action": r.action,
                "run_id": r.run_id,
                "detail": r.detail,
                "hash": r.hash,
            }
            for r in rows
        ],
        "next_cursor": rows[-1].id if len(rows) == limit else None,
        "chain_broken_at": audit.verify_chain(db) if verify else None,
    }


@router.get("/memories")
def list_memories(
    _: Viewer, db: DB, limit: Annotated[int, Query(le=100)] = 50
) -> list[dict[str, Any]]:
    rows = db.scalars(select(Memory).order_by(Memory.id.desc()).limit(limit))
    return [
        {
            "id": m.id,
            "content": m.content,
            "source": m.source,
            "trust": m.trust,
            "run_id": m.run_id,
            "created_at": m.created_at,
        }
        for m in rows
    ]


def _json(obj: Any) -> str:
    return json.dumps(obj, default=str)
