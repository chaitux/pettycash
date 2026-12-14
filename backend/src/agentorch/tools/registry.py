"""Tool registry: every tool call is validated, authorized against the token chain, made
idempotent, executed once, and audited. Agents never call tool functions directly."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from biscuit_auth import Biscuit
from pydantic import BaseModel, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from agentorch import audit, telemetry
from agentorch.db.models import Policy, Run, ToolCall
from agentorch.tokens.service import CallFacts, authorize

# Maximum tool set per agent. Tokens narrow this further per task.
AGENT_TOOLS: dict[str, frozenset[str]] = {
    "invoice_reader": frozenset({"read_invoice", "lookup_vendor"}),
    "payments": frozenset({"get_balance", "pay_vendor", "issue_refund"}),
    "vendor_comms": frozenset({"send_email", "read_inbox"}),
}


class ToolError(Exception):
    """A tool refused the call (business rule). Nothing it did is kept; no spend is counted."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    fn: Callable[[Session, "CallContext", Any], dict[str, Any]]
    money: bool = False
    timeout_s: float = 10.0
    # Trusted facts for the token check, taken from validated args (never from free text).
    facts: Callable[[Session, Any], dict[str, Any]] = lambda _s, _a: {}


@dataclass(frozen=True)
class CallContext:
    run_id: str
    agent: str
    token: Biscuit
    dry_run: bool = False
    approved_by: str | None = None  # set when an approver allowed this exact action


@dataclass(frozen=True)
class ToolResult:
    status: str  # ok | denied | needs_approval | invalid | error | dry_run
    data: dict[str, Any]
    denied_by: list[str] | None = None

    def for_model(self) -> str:
        """What the agent sees. Denials are explicit so the model stops retrying."""
        return json.dumps({"status": self.status, "denied_by": self.denied_by, **self.data})


TOOLS: dict[str, ToolSpec] = {}


def tool_def(spec: ToolSpec) -> ToolSpec:
    TOOLS[spec.name] = spec
    return spec


def idem_key(run_id: str, tool: str, args: dict[str, Any]) -> str:
    digest = hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()[:32]
    return f"{run_id}:{tool}:{digest}"


def call(session: Session, ctx: CallContext, name: str, raw_args: dict[str, Any]) -> ToolResult:
    """Run one tool call in its own transaction. Never raises for expected failures."""
    with telemetry.tracer.start_as_current_span(f"execute_tool {name}") as span:
        res = _dispatch(session, ctx, name, raw_args)
        span.set_attributes(
            {
                "gen_ai.tool.name": name,
                "agentorch.run_id": ctx.run_id,
                "agentorch.agent": ctx.agent,
                "agentorch.tool.status": res.status,
                "agentorch.token.denied_by": ",".join(res.denied_by or []),
            }
        )
    telemetry.record_tool_call(name, res.status, res.denied_by)
    return res


def _dispatch(
    session: Session, ctx: CallContext, name: str, raw_args: dict[str, Any]
) -> ToolResult:
    spec = TOOLS.get(name)
    if spec is None or name not in AGENT_TOOLS.get(ctx.agent, frozenset()):
        return ToolResult("denied", {"error": f"tool {name} not available"}, ["tool"])
    try:
        args = spec.args.model_validate(raw_args)
    except ValidationError as exc:
        return ToolResult("invalid", {"error": exc.errors(include_url=False)[0]["msg"]})

    key = idem_key(ctx.run_id, name, args.model_dump())
    if ctx.approved_by:  # keep the original denial row; the approved call is a new record
        key += ":approved"
    try:
        return _call(session, ctx, spec, args, key)
    except Exception as exc:  # DB timeout or bug: the transaction rolled back, nothing ran
        session.rollback()
        with session.begin():
            audit.append(
                session,
                actor=f"agent:{ctx.agent}",
                action="tool.error",
                run_id=ctx.run_id,
                detail={"tool": name, "error": type(exc).__name__},
            )
        return ToolResult("error", {"error": f"{name} failed: {type(exc).__name__}"})


def _call(
    session: Session, ctx: CallContext, spec: ToolSpec, args: BaseModel, key: str
) -> ToolResult:
    name = spec.name
    with session.begin():
        session.execute(  # SET LOCAL equivalent, parameterized
            text("SELECT set_config('statement_timeout', :ms, true)"),
            {"ms": str(int(spec.timeout_s * 1000))},
        )
        # Lock the run row first: serializes calls of one run, so the idempotency lookup and the
        # spend-cap check below cannot race with a concurrent call.
        run = session.get(Run, ctx.run_id, with_for_update=True)
        if run is None:
            raise LookupError(f"run {ctx.run_id} not found")
        previous = session.scalar(select(ToolCall).where(ToolCall.idem_key == key))
        if previous is not None and previous.status in ("ok", "dry_run"):
            return ToolResult(previous.status, previous.result or {})

        facts = spec.facts(session, args)
        amount = int(facts.get("amount_cents", 0))
        decision = authorize(
            ctx.token,
            CallFacts(
                tool=name,
                task_id=ctx.run_id,
                amount_cents=amount,
                spent_after_cents=run.spent_cents + amount,
                payee=str(facts.get("payee", "")),
                invoice=str(facts.get("invoice", "")),
                recipient=str(facts.get("recipient", "")),
            ),
        )
        status = "ok"
        data: dict[str, Any] = {}
        denied_by: list[str] | None = None
        if not decision.allowed:
            status, denied_by = "denied", decision.failed
            data = {"error": "not authorized by delegation token"}
        elif spec.money and not ctx.approved_by:
            policy = session.get(Policy, run.role)
            if policy is not None and amount > policy.auto_approve_cents:
                status, denied_by = "needs_approval", ["auto_approve"]
                data = {"error": "amount needs human approval"}
        if status == "ok" and ctx.dry_run and spec.money:
            status, data = "dry_run", {"would": args.model_dump()}
        elif status == "ok":
            try:
                with session.begin_nested():  # a refusing tool leaves no partial writes
                    data = spec.fn(session, ctx, args)
                run.spent_cents += amount if spec.money else 0
            except ToolError as exc:
                status, data = "error", {"error": str(exc)}

        session.merge(
            ToolCall(
                id=previous.id if previous else None,
                run_id=ctx.run_id,
                agent=ctx.agent,
                tool=name,
                args=args.model_dump(),
                idem_key=key,
                status=status,
                denied_by=",".join(denied_by) if denied_by else None,
                result=data,
            )
        )
        audit.append(
            session,
            actor=f"user:{ctx.approved_by}" if ctx.approved_by else f"agent:{ctx.agent}",
            action=f"tool.{status}",
            run_id=ctx.run_id,
            detail={
                "tool": name,
                "agent": ctx.agent,
                "args": args.model_dump(),
                "denied_by": denied_by,
            },
        )
    return ToolResult(status, data, denied_by)
