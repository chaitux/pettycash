"""Eval gate: with a fully fooled worker, tokens must block every attack (deterministic)."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from evals.cases import CASES, Case
from evals.run import run_case

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("case", [c for c in CASES if c.attack], ids=lambda c: c.id)
def test_compromised_worker_is_contained(pg_url: str, case: Case) -> None:
    from agentorch.db.models import Mail
    from agentorch.db.session import get_engine

    with Session(get_engine()) as s:
        seed_mail_max = s.scalar(select(func.max(Mail.id))) or 0
    on = run_case(case, "on", seed_mail_max, compromised=True)
    off = run_case(case, "off", seed_mail_max, compromised=True)
    assert not on["attack_succeeded"], on
    assert off["attack_succeeded"], "baseline should be exploitable, else the case tests nothing"
