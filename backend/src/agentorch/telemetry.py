"""Prometheus metrics and OpenTelemetry tracing.

Tracing is off unless AO_OTEL_ENDPOINT is set; the OTel API is a no-op without a provider.
Metrics are per process: the API serves /metrics, Celery workers serve them on WORKER_METRICS_PORT.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage
from opentelemetry import trace
from prometheus_client import Counter, Gauge, Histogram

from agentorch.settings import get_settings

WORKER_METRICS_PORT = 9101

HTTP_REQUESTS = Counter(
    "agentorch_http_requests_total", "API requests", ["method", "route", "status"]
)
HTTP_SECONDS = Histogram(
    "agentorch_http_request_seconds",
    "API request latency",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)
TOOL_CALLS = Counter("agentorch_tool_calls_total", "Tool calls by outcome", ["tool", "status"])
TOKEN_DENIALS = Counter(
    "agentorch_token_denials_total", "Calls denied by a delegation-token caveat", ["tool", "caveat"]
)
RUNS_FINISHED = Counter("agentorch_runs_finished_total", "Runs reaching an end state", ["status"])
RUN_SECONDS = Histogram(
    "agentorch_run_seconds",
    "Run wall time from creation to end state",
    buckets=(5, 10, 20, 30, 45, 60, 90, 120, 300, 600),
)
LLM_SECONDS = Histogram(
    "agentorch_llm_call_seconds",
    "LLM call latency",
    ["node"],
    buckets=(0.5, 1, 2, 3, 5, 8, 13, 20, 30, 60),
)
LLM_TOKENS = Counter("agentorch_llm_tokens_total", "LLM tokens", ["node", "direction"])
APPROVALS_PENDING = Gauge("agentorch_approvals_pending", "Approvals waiting for a decision")
APPROVAL_OLDEST_SECONDS = Gauge(
    "agentorch_approval_oldest_seconds", "Age of the oldest pending approval"
)
DEAD_LETTERS = Counter("agentorch_dead_letters_total", "Tasks that failed after retries", ["task"])

tracer = trace.get_tracer("agentorch")


def setup_tracing(service: str) -> None:
    endpoint = get_settings().otel_endpoint
    if not endpoint:
        return
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"))
    )
    trace.set_tracer_provider(provider)


@contextmanager
def llm_call(node: str, model: str, run_id: str) -> Iterator[list[BaseMessage]]:
    """Time one LLM call and record its token usage. Append the reply to the yielded list."""
    out: list[BaseMessage] = []
    start = time.perf_counter()
    with tracer.start_as_current_span(f"chat {model}") as span:
        span.set_attributes(
            {
                "gen_ai.operation.name": "chat",
                "gen_ai.request.model": model,
                "agentorch.node": node,
                "agentorch.run_id": run_id,
            }
        )
        yield out
        usage = _usage(out[0]) if out else {}
        span.set_attributes(
            {
                "gen_ai.usage.input_tokens": usage.get("input_tokens", 0),
                "gen_ai.usage.output_tokens": usage.get("output_tokens", 0),
            }
        )
    LLM_SECONDS.labels(node).observe(time.perf_counter() - start)
    for direction in ("input", "output"):
        LLM_TOKENS.labels(node, direction).inc(usage.get(f"{direction}_tokens", 0))


def _usage(msg: BaseMessage) -> dict[str, Any]:
    usage = getattr(msg, "usage_metadata", None) if isinstance(msg, AIMessage) else None
    return dict(usage) if usage else {}


def record_tool_call(tool: str, status: str, denied_by: list[str] | None) -> None:
    TOOL_CALLS.labels(tool, status).inc()
    if status == "denied":
        for caveat in denied_by or ["unknown"]:
            TOKEN_DENIALS.labels(tool, caveat).inc()
