import logging
from collections.abc import MutableMapping
from typing import Any

import structlog
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Gauge, Histogram

from iam_architect.core.config import Settings

HTTP_SECONDS = Histogram("iam_http_request_seconds", "API request time", ["method", "route", "status"])
OPA_SECONDS = Histogram(
    "iam_opa_decision_seconds", "OPA decision time", buckets=(0.001, 0.0025, 0.005, 0.01, 0.02, 0.05, 0.1, 0.5, 2)
)
DECISIONS = Counter("iam_authorization_decisions_total", "Authorization decisions", ["action", "result"])
AGENT_SECONDS = Histogram(
    "iam_agent_execution_seconds", "Agent run time", ["agent", "status"], buckets=(0.1, 0.5, 1, 2, 5, 10, 30, 60, 180)
)
LLM_TOKENS = Counter("iam_llm_tokens_total", "Model tokens", ["agent", "direction"])
LLM_COST = Counter("iam_llm_cost_usd_total", "Model cost in US dollars", ["agent"])
WORKFLOWS = Counter("iam_workflows_total", "Workflow outcomes", ["outcome"])
ACTIVE = Gauge("iam_workflows_running", "Workflows running in this worker")
FINDINGS = Counter("iam_security_findings_total", "Security findings", ["severity"])
POLICY_TESTS = Counter("iam_policy_tests_total", "Policy test results", ["suite", "result"])
APPROVAL_SECONDS = Histogram(
    "iam_approval_wait_seconds", "Time from approval request to decision", buckets=(60, 600, 3600, 14400, 86400, 604800)
)


def _add_trace_id(_: Any, __: str, event: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    span = trace.get_current_span().get_span_context()
    if span.is_valid:
        event["trace_id"] = f"{span.trace_id:032x}"
    return event


def configure(cfg: Settings) -> None:
    logging.basicConfig(level=cfg.log_level, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _add_trace_id,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(cfg.log_level)),
    )
    provider = TracerProvider(resource=Resource.create({"service.name": f"iam-architect-{cfg.service_name}"}))
    if cfg.otlp_endpoint:
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{cfg.otlp_endpoint}/v1/traces")))
    trace.set_tracer_provider(provider)


tracer = trace.get_tracer("iam_architect")


def current_trace_id() -> str | None:
    ctx = trace.get_current_span().get_span_context()
    return f"{ctx.trace_id:032x}" if ctx.is_valid else None
