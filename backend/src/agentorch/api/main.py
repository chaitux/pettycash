import uuid
from collections.abc import Awaitable, Callable

import redis
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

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
        if int(request.headers.get("content-length") or 0) > MAX_BODY:
            return problem(413, "Request body too large")
        correlation_id.set(request.headers.get("X-Request-ID") or uuid.uuid4().hex)
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        response.headers["X-Request-ID"] = correlation_id.get()
        return response

    app.include_router(router)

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


def problem(status: int, title: str, detail: str | None = None) -> JSONResponse:
    """RFC 9457 problem details."""
    body = {"type": "about:blank", "title": title, "status": status}
    if detail:
        body["detail"] = detail
    return JSONResponse(body, status_code=status, media_type="application/problem+json")


app = create_app()
