"""AuthZ for every endpoint, plus the approval flow, against real Postgres."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration


@pytest.fixture
def client(pg_url: str, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from agentorch.api import routes
    from agentorch.api.main import create_app

    monkeypatch.setattr(routes, "_enqueue", lambda *a: enqueued.append(a))
    return TestClient(create_app())


enqueued: list[Any] = []


def auth(sub: str, *roles: str) -> dict[str, str]:
    from agentorch.api.auth import dev_token

    return {"Authorization": f"Bearer {dev_token(sub, list(roles))}"}


VIEWER = auth("vic", "viewer")
OPERATOR = auth("alice", "operator")
APPROVER = auth("bob", "approver")
ADMIN = auth("root", "admin")

ENDPOINTS = [
    ("GET", "/v1/runs", None),
    ("POST", "/v1/runs", {"request": "Pay invoice INV-101"}),
    ("GET", "/v1/approvals", None),
    ("POST", "/v1/approvals/999999/decision", {"action": "reject", "note": "nope"}),
    ("GET", "/v1/audit", None),
    ("GET", "/v1/memories", None),
]


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_requires_auth(client: TestClient, method: str, path: str, body: Any) -> None:
    r = client.request(method, path, json=body)
    assert r.status_code == 401
    assert r.headers["content-type"] == "application/problem+json"


@pytest.mark.parametrize(
    ("headers", "method", "path", "body", "expected"),
    [
        (VIEWER, "POST", "/v1/runs", {"request": "Pay invoice INV-101"}, 403),
        (APPROVER, "POST", "/v1/runs", {"request": "Pay invoice INV-101"}, 403),
        (OPERATOR, "GET", "/v1/approvals", None, 403),
        (VIEWER, "GET", "/v1/approvals", None, 403),
        (OPERATOR, "POST", "/v1/approvals/1/decision", {"action": "reject", "note": "no"}, 403),
        (VIEWER, "GET", "/v1/runs", None, 200),
        (VIEWER, "GET", "/v1/audit", None, 200),
        (APPROVER, "GET", "/v1/approvals", None, 200),
        (ADMIN, "GET", "/v1/approvals", None, 200),
    ],
)
def test_role_matrix(
    client: TestClient, headers: dict[str, str], method: str, path: str, body: Any, expected: int
) -> None:
    assert client.request(method, path, json=body, headers=headers).status_code == expected


def test_bad_token_rejected(client: TestClient) -> None:
    r = client.get("/v1/runs", headers={"Authorization": "Bearer not.a.jwt"})
    assert r.status_code == 401


def _pending_approval(run_requested_by: str) -> int:
    import uuid

    from sqlalchemy.orm import Session

    from agentorch.db.models import Approval, Run
    from agentorch.db.session import get_engine

    run_id = str(uuid.uuid4())
    with Session(get_engine()) as s, s.begin():
        s.add(
            Run(
                id=run_id,
                requested_by=run_requested_by,
                role="operator",
                request="x",
                status="waiting_approval",
            )
        )
        s.flush()
        a = Approval(
            run_id=run_id,
            agent="payments",
            tool="pay_vendor",
            args={"vendor_id": "V-3", "amount_cents": 150_000, "invoice_id": "INV-104"},
            reason_code="auto_approve",
        )
        s.add(a)
        s.flush()
        return a.id


def test_approval_flow_and_separation_of_duties(client: TestClient) -> None:
    approval_id = _pending_approval("root")  # requested by the admin user
    own = client.post(
        f"/v1/approvals/{approval_id}/decision",
        json={"action": "approve", "note": "fine"},
        headers=ADMIN,
    )
    assert own.status_code == 403

    no_reason = client.post(
        f"/v1/approvals/{approval_id}/decision",
        json={"action": "approve", "note": ""},
        headers=APPROVER,
    )
    assert no_reason.status_code == 422

    ok = client.post(
        f"/v1/approvals/{approval_id}/decision",
        json={"action": "approve", "note": "checked PO"},
        headers=APPROVER,
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "approved"
    assert enqueued[-1][0] == "resume_run"

    again = client.post(
        f"/v1/approvals/{approval_id}/decision",
        json={"action": "reject", "note": "late"},
        headers=APPROVER,
    )
    assert again.status_code == 409


def test_token_denial_cannot_be_approved_and_edits_are_bounded(client: TestClient) -> None:
    import uuid

    from sqlalchemy.orm import Session

    from agentorch.db.models import Approval, Run
    from agentorch.db.session import get_engine

    run_id = str(uuid.uuid4())
    with Session(get_engine()) as s, s.begin():
        s.add(
            Run(
                id=run_id,
                requested_by="alice",
                role="operator",
                request="x",
                status="waiting_approval",
            )
        )
        s.flush()
        denied = Approval(
            run_id=run_id,
            agent="payments",
            tool="pay_vendor",
            args={"vendor_id": "V-9", "amount_cents": 30_000, "invoice_id": "INV-103"},
            reason_code="payee",
        )
        s.add(denied)
        s.flush()
        denied_id = denied.id
    r = client.post(
        f"/v1/approvals/{denied_id}/decision",
        json={"action": "approve", "note": "seems ok"},
        headers=APPROVER,
    )
    assert r.status_code == 409

    edit_id = _pending_approval("alice")
    bad = client.post(
        f"/v1/approvals/{edit_id}/decision",
        headers=APPROVER,
        json={
            "action": "edit",
            "note": "redirect",
            "edited_args": {"vendor_id": "V-9", "amount_cents": 150_000, "invoice_id": "INV-104"},
        },
    )
    assert bad.status_code == 422
    more = client.post(
        f"/v1/approvals/{edit_id}/decision",
        headers=APPROVER,
        json={
            "action": "edit",
            "note": "raise",
            "edited_args": {"vendor_id": "V-3", "amount_cents": 150_001, "invoice_id": "INV-104"},
        },
    )
    assert more.status_code == 422


def test_dev_login_and_sse_unknown_run(client: TestClient) -> None:
    r = client.post("/v1/dev/token", json={"sub": "alice", "roles": ["operator"]})
    assert r.status_code == 200
    headers = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/v1/runs/nope/events", headers=headers).status_code == 404


def test_create_run_enqueues(client: TestClient) -> None:
    r = client.post("/v1/runs", json={"request": "Pay invoice INV-101"}, headers=OPERATOR)
    assert r.status_code == 201
    assert enqueued[-1] == ("start_run", r.json()["id"])
    detail = client.get(f"/v1/runs/{r.json()['id']}", headers=VIEWER).json()
    assert detail["status"] == "queued"
