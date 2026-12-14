"""Attenuating delegation tokens (ADR 0004).

The root block is minted from the requesting user's policy. Each delegation appends a block that
can only add checks, so a child token is never wider than its parent. Every tool call is authorized
against the whole chain plus runtime facts supplied here, never by the LLM.

Caveat values must come from trusted data (policy table, authenticated request, vendor master).
"""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from biscuit_auth import (
    Algorithm,
    AuthorizerBuilder,
    Biscuit,
    BiscuitBuilder,
    BlockBuilder,
    KeyPair,
    PrivateKey,
    PublicKey,
)

CAVEATS = ("tool", "amount", "payee", "invoice", "recipient", "spent", "time", "task", "depth")
_FAILED = re.compile(r"check if (\w+)\(")


@dataclass(frozen=True)
class Grant:
    """Restrictions for one block. None means 'no restriction added by this block'."""

    tools: frozenset[str] | None = None
    max_amount_cents: int | None = None
    spend_cap_cents: int | None = None
    payees: frozenset[str] | None = None
    invoices: frozenset[str] | None = None
    recipients: frozenset[str] | None = None
    expires_at: datetime | None = None
    max_depth: int | None = None


@dataclass(frozen=True)
class CallFacts:
    tool: str
    task_id: str
    spent_after_cents: int = 0  # run's spend including this call
    amount_cents: int = 0
    payee: str = ""
    invoice: str = ""
    recipient: str = ""


@dataclass
class Decision:
    allowed: bool
    failed: list[str] = field(default_factory=list)  # caveat names, e.g. ["payee"]


def load_keypair(private_hex: str) -> KeyPair:
    # The bundled type stubs lag the runtime API (0.4.0 takes an algorithm argument).
    key = PrivateKey.from_bytes(bytes.fromhex(private_hex), Algorithm.Ed25519)  # type: ignore[call-arg,attr-defined]
    return KeyPair.from_private_key(key)


def new_private_hex() -> str:
    return bytes(KeyPair().private_key.to_bytes()).hex()


def _checks(g: Grant) -> tuple[str, dict[str, object]]:
    # Empty strings are allowed in payee/recipient sets because non-money tools report "".
    lines: list[str] = []
    params: dict[str, object] = {}
    if g.tools is not None:
        lines.append("check if tool($t), {tools}.contains($t);")
        params["tools"] = set(g.tools)
    if g.max_amount_cents is not None:
        lines.append("check if amount($a), $a <= {max_amount};")
        params["max_amount"] = g.max_amount_cents
    if g.spend_cap_cents is not None:
        lines.append("check if spent($s), $s <= {spend_cap};")
        params["spend_cap"] = g.spend_cap_cents
    if g.payees is not None:
        lines.append("check if payee($p), {payees}.contains($p);")
        params["payees"] = set(g.payees) | {""}
    if g.invoices is not None:
        lines.append("check if invoice($i), {invoices}.contains($i);")
        params["invoices"] = set(g.invoices) | {""}
    if g.recipients is not None:
        lines.append("check if recipient($r), {recipients}.contains($r);")
        params["recipients"] = set(g.recipients) | {""}
    if g.expires_at is not None:
        lines.append("check if time($n), $n <= {exp};")
        params["exp"] = g.expires_at
    if g.max_depth is not None:
        lines.append("check if depth($d), $d <= {max_depth};")
        params["max_depth"] = g.max_depth
    return "\n".join(lines), params


def mint_root(kp: KeyPair, user: str, task_id: str, grant: Grant, ttl_s: int) -> Biscuit:
    if grant.expires_at is None:
        grant = Grant(
            **{**grant.__dict__, "expires_at": datetime.now(UTC) + timedelta(seconds=ttl_s)}
        )
    code, params = _checks(grant)
    code = "user({user}); check if task($id), $id == {task};\n" + code
    return BiscuitBuilder(code, {**params, "user": user, "task": task_id}).build(kp.private_key)


def attenuate(token: Biscuit, grant: Grant) -> Biscuit:
    code, params = _checks(grant)
    if not code:
        return token
    return token.append(BlockBuilder(code, params))


def authorize(token: Biscuit, facts: CallFacts) -> Decision:
    builder = AuthorizerBuilder(
        "tool({tool}); task({task}); amount({amount}); spent({spent}); payee({payee});"
        " invoice({invoice}); recipient({recipient}); depth({depth}); allow if true;",
        {
            "tool": facts.tool,
            "task": facts.task_id,
            "amount": facts.amount_cents,
            "spent": facts.spent_after_cents,
            "payee": facts.payee,
            "invoice": facts.invoice,
            "recipient": facts.recipient,
            "depth": token.block_count() - 1,
        },
    )
    builder.set_time()  # type: ignore[attr-defined]
    try:
        builder.build(token).authorize()
    except Exception as exc:  # biscuit raises AuthorizationError with the failed checks
        failed = sorted({m for m in _FAILED.findall(str(exc)) if m in CAVEATS}) or ["unknown"]
        return Decision(False, failed)
    return Decision(True)


def encode(token: Biscuit) -> str:
    return str(token.to_base64())


def decode(data: str, public_key: PublicKey) -> Biscuit:
    return Biscuit.from_base64(data, public_key)


def describe(token: Biscuit) -> list[str]:
    """Readable source of every block, for the UI and audit."""
    return [str(token.block_source(i)) for i in range(token.block_count())]
