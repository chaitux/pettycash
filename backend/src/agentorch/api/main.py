import time
import uuid
from collections.abc import Awaitable, Callable

import redis
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app
from sqlalchemy import text

from agentorch import telemetry
from agentorch.api.routes import router
from agentorch.db.session import get_engine
from agentorch.log import correlation_id, setup_logging
from agentorch.settings import get_settings

MAX_BODY = 64 * 1024

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'",
}


def create_app() -> FastAPI:
    setup_logging()
    telemetry.setup_tracing("agentorch-api")
    settings = get_settings()
    app = FastAPI(title="agentorch", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "Last-Event-ID"],
    )

    @app.middleware("http")
    async def edge(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method in ("POST", "PUT", "PATCH"):
            length = request.headers.get("content-length")
            if length is None:  # chunked bodies could bypass the size check
                return problem(411, "Content-Length required")
            if int(length) > MAX_BODY:
                return problem(413, "Request body too large")
            if not limiter.allow(request.headers.get("authorization") or str(request.client)):
                return problem(429, "Too many requests")
        correlation_id.set(request.headers.get("X-Request-ID") or uuid.uuid4().hex)
        start = time.perf_counter()
        with telemetry.tracer.start_as_current_span(f"{request.method} {request.url.path}") as span:
            response = await call_next(request)
            # Route template, not the raw path, keeps label cardinality bounded.
            route = getattr(request.scope.get("route"), "path", "unmatched")
            span.update_name(f"{request.method} {route}")
            span.set_attributes(
                {
                    "http.request.method": request.method,
                    "http.route": route,
                    "http.response.status_code": response.status_code,
                }
            )
        telemetry.HTTP_REQUESTS.labels(request.method, route, str(response.status_code)).inc()
        telemetry.HTTP_SECONDS.labels(request.method, route).observe(time.perf_counter() - start)
        response.headers.update(SECURITY_HEADERS)
        response.headers["X-Request-ID"] = correlation_id.get()
        return response

    app.include_router(router)
    # Counts and latencies only, no request data. Reachable on the localhost-bound API port and
    # inside the compose network; not proxied by the UI.
    app.mount("/metrics", make_asgi_app())

    @app.exception_handler(HTTPException)
    async def http_problem(_: Request, exc: HTTPException) -> Response:
        return problem(exc.status_code, str(exc.detail))

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz() -> Response:
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
            redis.Redis.from_url(settings.broker_url, socket_timeout=2).ping()
        except Exception as exc:
            return problem(503, f"Not ready: {type(exc).__name__}")
        return JSONResponse({"status": "ready"})

    return app


class Limiter:
    """Fixed one-minute window per caller, in process memory.

    Per API process only; move to Valkey (INCR + EXPIRE) when running several API replicas.
    """

    def __init__(self, per_min: int) -> None:
        self.per_min = per_min
        self.hits: dict[str, tuple[int, int]] = {}

    def allow(self, key: str) -> bool:
        window = int(time.time() // 60)
        start, count = self.hits.get(key, (window, 0))
        count = count + 1 if start == window else 1
        self.hits[key] = (window, count)
        if len(self.hits) > 10_000:
            self.hits = {k: v for k, v in self.hits.items() if v[0] == window}
        return count <= self.per_min


limiter = Limiter(get_settings().rate_limit_per_min)


def problem(status: int, title: str, detail: str | None = None) -> JSONResponse:
    """RFC 9457 problem details."""
    body = {"type": "about:blank", "title": title, "status": status}
    if detail:
        body["detail"] = detail
    return JSONResponse(body, status_code=status, media_type="application/problem+json")


app = create_app()
