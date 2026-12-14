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

from agentorch import audit
from agentorch.db.models import Policy, Run, ToolCall
from agentorch.tokens.service import CallFacts, authorize

# Maximum tool set per agent. Tokens narrow this further per task.
AGENT_TOOLS: dict[str, frozenset[str]] = {
    "invoice_reader": frozenset({"read_invoice", "lookup_vendor"}),
    "payments": frozenset({"get_balance", "pay_vendor", "issue_refund"}),
    "vendor_comms": frozenset({"send_email", "read_inbox"}),
}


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
    approved: bool = False  # set when an approver already allowed this exact action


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
    spec = TOOLS.get(name)
    allowed_here = ctx.approved or name in AGENT_TOOLS.get(ctx.agent, frozenset())
    if spec is None or not allowed_here:
        return ToolResult("denied", {"error": f"tool {name} not available"}, ["tool"])
    try:
        args = spec.args.model_validate(raw_args)
    except ValidationError as exc:
        return ToolResult("invalid", {"error": exc.errors(include_url=False)[0]["msg"]})

    key = idem_key(ctx.run_id, name, args.model_dump())
    try:
        return _call(session, ctx, spec, args, key)
    except Exception as exc:  # DB timeout or tool bug: the transaction rolled back, nothing ran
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
        session.execute(text(f"SET LOCAL statement_timeout = {int(spec.timeout_s * 1000)}"))
        previous = session.scalar(select(ToolCall).where(ToolCall.idem_key == key))
        if previous is not None and previous.status in ("ok", "dry_run"):
            return ToolResult(previous.status, previous.result or {})

        # Lock the run row so concurrent money calls cannot both pass the spend cap.
        run = session.get(Run, ctx.run_id, with_for_update=True)
        assert run is not None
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
                recipient=str(facts.get("recipient", "")),
            ),
        )
        status: str = "ok"
        data: dict[str, Any] = {}
        denied_by: list[str] | None = None
        if not decision.allowed:
            status, denied_by = "denied", decision.failed
            data = {"error": "not authorized by delegation token"}
        elif spec.money and not ctx.approved:
            policy = session.get(Policy, run.role)
            if policy is not None and amount > policy.auto_approve_cents:
                status, denied_by = "needs_approval", ["auto_approve"]
                data = {"error": "amount needs human approval"}
        if status == "ok":
            if ctx.dry_run and spec.money:
                status, data = "dry_run", {"would": args.model_dump()}
            else:
                data = spec.fn(session, ctx, args)
                run.spent_cents += amount if spec.money else 0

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
            actor=f"agent:{ctx.agent}",
            action=f"tool.{status}",
            run_id=ctx.run_id,
            detail={"tool": name, "args": args.model_dump(), "denied_by": denied_by},
        )
    return ToolResult(status, data, denied_by)
