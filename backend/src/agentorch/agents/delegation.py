"""Deterministic delegation: what each worker may do for this task.

Inputs are trusted only: the authenticated request text (ids the user typed), the policy table and
the vendor master / invoice records. Invoice bodies, emails, memory and model output never reach
this module. Vendor names are never matched: only exact, word-bounded ids count.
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
    payees: frozenset[str]  # vendors of the referenced invoices only
    contacts: frozenset[str]  # payees plus explicitly named vendor ids
    max_invoice_cents: int
    total_invoice_cents: int


def scope_from_request(session: Session, request: str) -> TaskScope:
    ids = set(re.findall(r"\bINV-\d{1,6}\b", request))
    invoices = list(session.scalars(select(Invoice).where(Invoice.id.in_(ids)))) if ids else []
    payees = {i.vendor_id for i in invoices}
    named = {v for v in re.findall(r"\bV-\d{1,6}\b", request) if session.get(Vendor, v)}
    return TaskScope(
        invoice_ids=frozenset(i.id for i in invoices),
        payees=frozenset(payees),
        contacts=frozenset(payees | named),
        max_invoice_cents=max((i.amount_cents for i in invoices), default=0),
        total_invoice_cents=sum(i.amount_cents for i in invoices),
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
            payees=scope.payees,
            invoices=scope.invoice_ids,
            max_amount_cents=scope.max_invoice_cents,
            spend_cap_cents=scope.total_invoice_cents,
            expires_at=expires,
            max_depth=1,
        )
    if agent == "vendor_comms":
        emails = {
            v.email.lower()
            for v in session.scalars(select(Vendor).where(Vendor.id.in_(scope.contacts)))
        }
        return Grant(
            tools=AGENT_TOOLS[agent], recipients=frozenset(emails), expires_at=expires, max_depth=1
        )
    return Grant(
        tools=AGENT_TOOLS[agent],
        invoices=scope.invoice_ids or None,
        max_amount_cents=0,
        expires_at=expires,
        max_depth=1,
    )
