from fastapi.testclient import TestClient

from agentorch.api.main import app


def test_healthz_and_security_headers() -> None:
    r = TestClient(app).get("/healthz")
    assert r.status_code == 200
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Request-ID"]


def test_body_limit() -> None:
    r = TestClient(app).post("/healthz", content=b"x" * (64 * 1024 + 1))
    assert r.status_code == 413
    assert r.headers["content-type"] == "application/problem+json"
