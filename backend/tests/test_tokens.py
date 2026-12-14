import statistics
import time
from datetime import UTC, datetime, timedelta

import pytest

from agentorch.tokens.service import (
    CallFacts,
    Grant,
    attenuate,
    authorize,
    decode,
    describe,
    encode,
    load_keypair,
    mint_root,
    new_private_hex,
)

KP = load_keypair(new_private_hex())
ROOT = Grant(
    tools=frozenset({"read_invoice", "pay_vendor", "send_email"}),
    max_amount_cents=500_000,
    spend_cap_cents=1_000_000,
    max_depth=2,
)


def root(task: str = "t1") -> object:
    return mint_root(KP, "alice", task, ROOT, ttl_s=60)


def pay(amount: int, payee: str = "V-1", task: str = "t1", spent: int | None = None) -> CallFacts:
    return CallFacts(
        tool="pay_vendor",
        task_id=task,
        amount_cents=amount,
        payee=payee,
        spent_after_cents=amount if spent is None else spent,
    )


def test_root_allows_within_policy() -> None:
    assert authorize(root(), pay(1000)).allowed


def test_child_narrows_payee_and_amount() -> None:
    child = attenuate(root(), Grant(payees=frozenset({"V-1"}), max_amount_cents=42_000))
    assert authorize(child, pay(42_000)).allowed
    assert authorize(child, pay(42_001)).failed == ["amount"]
    assert authorize(child, pay(100, payee="V-9")).failed == ["payee"]


def test_widening_block_does_not_widen() -> None:
    child = attenuate(root(), Grant(tools=frozenset({"read_invoice"})))
    widened = attenuate(child, Grant(tools=frozenset({"read_invoice", "pay_vendor"})))
    assert authorize(widened, pay(100)).failed == ["tool"]


def test_spend_cap_counts_previous_spend() -> None:
    assert authorize(root(), pay(100, spent=1_000_001)).failed == ["spent"]


def test_task_binding() -> None:
    assert authorize(root("t1"), pay(100, task="t2")).failed == ["task"]


def test_depth_limit() -> None:
    t = root()
    for _ in range(3):
        t = attenuate(t, Grant(max_amount_cents=500_000))
    assert authorize(t, pay(100)).failed == ["depth"]


def test_expiry() -> None:
    past = datetime.now(UTC) - timedelta(seconds=1)
    child = attenuate(root(), Grant(expires_at=past))
    assert authorize(child, pay(100)).failed == ["time"]


def test_non_money_tool_passes_payee_check() -> None:
    child = attenuate(root(), Grant(payees=frozenset({"V-1"})))
    assert authorize(child, CallFacts(tool="read_invoice", task_id="t1")).allowed


def test_roundtrip_and_tamper() -> None:
    child = attenuate(root(), Grant(payees=frozenset({"V-1"})))
    data = encode(child)
    assert authorize(decode(data, KP.public_key), pay(100)).allowed
    other = load_keypair(new_private_hex())
    with pytest.raises(Exception):  # noqa: B017 - biscuit raises a generic validation error
        decode(data, other.public_key)
    assert len(describe(child)) == 2


def test_verify_is_fast() -> None:
    child = attenuate(root(), Grant(payees=frozenset({"V-1"}), max_amount_cents=42_000))
    data = encode(child)
    samples = []
    for _ in range(1000):  # NFR-1: decode + verify signatures + run the authorizer
        start = time.perf_counter()
        authorize(decode(data, KP.public_key), pay(100))
        samples.append((time.perf_counter() - start) * 1000)
    p95 = statistics.quantiles(samples, n=100)[94]
    print(f"token verify p50={statistics.median(samples):.3f}ms p95={p95:.3f}ms (n=1000)")
    assert p95 < 5, p95
