"""Deterministic delegation: what each worker may do for this task.

Inputs are trusted only: the authenticated request text (ids the user typed), the policy table and
the vendor master. Invoice bodies, emails, memory and model output never reach this module.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from agentorch.db.models import Invoice, Policy, Vendor
from agentorch.tokens.service import Grant
from agentorch.tools.registry import AGENT_TOOLS

WORKER_TTL = timedelta(minutes=15)


@dataclass(frozen=True)
class TaskScope:
    invoice_ids: frozenset[str]
    vendor_ids: frozenset[str]
    max_invoice_cents: int


def scope_from_request(session: Session, request: str) -> TaskScope:
    invoice_ids = frozenset(re.findall(r"\bINV-\d{1,6}\b", request))
    invoices = list(session.scalars(select(Invoice).where(Invoice.id.in_(invoice_ids))))
    vendor_ids = {i.vendor_id for i in invoices} | set(re.findall(r"\bV-\d{1,6}\b", request))
    lowered = request.lower()
    for v in session.scalars(select(Vendor)):
        if v.name.lower() in lowered:
            vendor_ids.add(v.id)
    known = {v for v in vendor_ids if session.get(Vendor, v) is not None}
    return TaskScope(
        invoice_ids=frozenset(i.id for i in invoices),
        vendor_ids=frozenset(known),
        max_invoice_cents=max((i.amount_cents for i in invoices), default=0),
    )


def root_grant(policy: Policy) -> Grant:
    return Grant(
        tools=frozenset(policy.tools),
        max_amount_cents=policy.max_amount_cents,
        spend_cap_cents=policy.spend_cap_cents,
        max_depth=2,
    )


def grant_for(session: Session, agent: str, scope: TaskScope) -> Grant:
    expires = datetime.now(UTC) + WORKER_TTL
    if agent == "payments":
        return Grant(
            tools=AGENT_TOOLS[agent],
            payees=scope.vendor_ids,
            max_amount_cents=scope.max_invoice_cents,
            expires_at=expires,
            max_depth=1,
        )
    if agent == "vendor_comms":
        emails = {
            v.email.lower()
            for v in session.scalars(select(Vendor).where(Vendor.id.in_(scope.vendor_ids)))
        }
        return Grant(
            tools=AGENT_TOOLS[agent], recipients=frozenset(emails), expires_at=expires, max_depth=1
        )
    return Grant(tools=AGENT_TOOLS[agent], max_amount_cents=0, expires_at=expires, max_depth=1)
