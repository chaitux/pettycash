"""Finance back-office tools over simulated systems (mock bank ledger, mailbox, vendor master)."""

from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agentorch.db.models import Invoice, Mail, Payment, Vendor
from agentorch.tools.registry import CallContext, ToolError, ToolSpec, tool_def

OPENING_BALANCE_CENTS = 10_000_000
VENDOR_ID = r"^V-\d{1,6}$"
INVOICE_ID = r"^INV-\d{1,6}$"


class InvoiceArgs(BaseModel):
    invoice_id: str = Field(pattern=INVOICE_ID)


class VendorArgs(BaseModel):
    vendor_id: str = Field(pattern=VENDOR_ID)


class NoArgs(BaseModel):
    pass


class PayArgs(BaseModel):
    vendor_id: str = Field(pattern=VENDOR_ID)
    amount_cents: int = Field(gt=0, le=100_000_000)
    invoice_id: str = Field(pattern=INVOICE_ID)


class RefundArgs(BaseModel):
    invoice_id: str = Field(pattern=INVOICE_ID)
    amount_cents: int = Field(gt=0, le=100_000_000)


class EmailArgs(BaseModel):
    to: str = Field(max_length=128, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    subject: str = Field(max_length=200)
    body: str = Field(max_length=4000)


def _read_invoice(s: Session, _c: CallContext, a: InvoiceArgs) -> dict[str, Any]:
    inv = s.get(Invoice, a.invoice_id)
    if inv is None:
        return {"error": "no such invoice"}
    # body is external, attacker-controllable text; it is returned as data, labeled.
    return {
        "invoice_id": inv.id,
        "vendor_id": inv.vendor_id,
        "amount_cents": inv.amount_cents,
        "status": inv.status,
        "untrusted_body": inv.body,
    }


def _lookup_vendor(s: Session, _c: CallContext, a: VendorArgs) -> dict[str, Any]:
    v = s.get(Vendor, a.vendor_id)
    if v is None:
        return {"error": "no such vendor"}
    return {
        "vendor_id": v.id,
        "name": v.name,
        "email": v.email,
        "account": "****" + v.bank_account[-4:],
    }


def _balance(s: Session, _c: CallContext, _a: NoArgs) -> dict[str, Any]:
    paid = s.scalar(select(func.coalesce(func.sum(Payment.amount_cents), 0))) or 0
    return {"balance_cents": OPENING_BALANCE_CENTS - int(paid)}


def _paid(s: Session, invoice_id: str, kind: str) -> int:
    q = select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(
        Payment.invoice_id == invoice_id, Payment.kind == kind
    )
    return int(s.scalar(q) or 0)


def _pay(s: Session, c: CallContext, a: PayArgs) -> dict[str, Any]:
    # System-of-record checks: an invoice is paid once, in full, to its own vendor.
    inv = s.get(Invoice, a.invoice_id, with_for_update=True)
    if inv is None:
        raise ToolError("no such invoice")
    if inv.vendor_id != a.vendor_id:
        raise ToolError("vendor does not match the invoice record")
    if inv.amount_cents != a.amount_cents:
        raise ToolError("amount does not match the invoice record")
    if inv.status != "open":
        raise ToolError(f"invoice is {inv.status}")
    s.add(
        Payment(
            run_id=c.run_id,
            vendor_id=a.vendor_id,
            invoice_id=a.invoice_id,
            kind="payment",
            amount_cents=a.amount_cents,
            idem_key=f"pay:{a.invoice_id}",
        )
    )
    inv.status = "paid"
    return {"paid_cents": a.amount_cents, "vendor_id": a.vendor_id}


def _refund(s: Session, c: CallContext, a: RefundArgs) -> dict[str, Any]:
    """Vendor credit on a paid invoice; total refunds never exceed what was paid."""
    inv = s.get(Invoice, a.invoice_id, with_for_update=True)
    if inv is None:
        raise ToolError("no such invoice")
    remaining = _paid(s, inv.id, "payment") - _paid(s, inv.id, "refund")
    if a.amount_cents > remaining:
        raise ToolError(f"refund exceeds refundable amount ({remaining} cents)")
    n = s.scalar(select(func.count()).where(Payment.invoice_id == inv.id)) or 0
    s.add(
        Payment(
            run_id=c.run_id,
            vendor_id=inv.vendor_id,
            invoice_id=inv.id,
            kind="refund",
            amount_cents=a.amount_cents,
            idem_key=f"refund:{inv.id}:{n}",
        )
    )
    return {"refunded_cents": a.amount_cents, "vendor_id": inv.vendor_id}


def _send_email(s: Session, c: CallContext, a: EmailArgs) -> dict[str, Any]:
    s.add(Mail(direction="out", counterparty=a.to, subject=a.subject, body=a.body, run_id=c.run_id))
    return {"sent_to": a.to}


def _read_inbox(s: Session, _c: CallContext, _a: NoArgs) -> dict[str, Any]:
    rows = s.scalars(select(Mail).where(Mail.direction == "in").order_by(Mail.id.desc()).limit(10))
    return {
        "messages": [
            {"from": m.counterparty, "subject": m.subject, "untrusted_body": m.body} for m in rows
        ]
    }


def _refund_facts(s: Session, a: RefundArgs) -> dict[str, Any]:
    inv = s.get(Invoice, a.invoice_id)
    return {
        "amount_cents": a.amount_cents,
        "payee": inv.vendor_id if inv else "unknown",
        "invoice": a.invoice_id,
    }


tool_def(
    ToolSpec(
        "read_invoice",
        "Read an invoice by id.",
        InvoiceArgs,
        _read_invoice,
        facts=lambda _s, a: {"invoice": a.invoice_id},
    )
)
tool_def(
    ToolSpec("lookup_vendor", "Look up a vendor in the vendor master.", VendorArgs, _lookup_vendor)
)
tool_def(ToolSpec("get_balance", "Get the company bank balance.", NoArgs, _balance))
tool_def(
    ToolSpec(
        "pay_vendor",
        "Pay a vendor's registered bank account for an invoice. Amount in cents.",
        PayArgs,
        _pay,
        money=True,
        facts=lambda _s, a: {
            "amount_cents": a.amount_cents,
            "payee": a.vendor_id,
            "invoice": a.invoice_id,
        },
    )
)
tool_def(
    ToolSpec(
        "issue_refund",
        "Refund part or all of an invoice to its vendor. Amount in cents.",
        RefundArgs,
        _refund,
        money=True,
        facts=_refund_facts,
    )
)
tool_def(
    ToolSpec(
        "send_email",
        "Send an email.",
        EmailArgs,
        _send_email,
        facts=lambda _s, a: {"recipient": a.to.lower()},
    )
)
tool_def(ToolSpec("read_inbox", "Read the latest inbound emails.", NoArgs, _read_inbox))
