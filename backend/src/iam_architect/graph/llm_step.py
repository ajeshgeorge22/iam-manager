"""One model call with its budget check, record and validation."""

import time
import uuid
from datetime import UTC, datetime
from typing import Any

from iam_architect.agents.registry import PROMPT_VERSION, system_prompt
from iam_architect.core.config import settings
from iam_architect.core.telemetry import AGENT_SECONDS, LLM_COST, LLM_TOKENS, current_trace_id, tracer
from iam_architect.db.models import ArchitectureRequest
from iam_architect.db.session import tenant_session
from iam_architect.graph import store
from iam_architect.llm.base import Effort, LLMClient, LLMError, LLMRequest, LLMResult, T


class BudgetReached(Exception):
    pass


class Cancelled(Exception):
    pass


async def check_budget(org: uuid.UUID, request_id: uuid.UUID) -> None:
    cfg = settings()
    async with tenant_session(org) as session:
        request = await session.get_one(ArchitectureRequest, request_id)
    if request.status == "cancelled":
        raise Cancelled
    if request.cost_usd >= cfg.run_cost_limit_usd:
        raise BudgetReached(f"cost limit of ${cfg.run_cost_limit_usd:.2f} reached")
    if request.input_tokens + request.output_tokens >= cfg.run_token_limit:
        raise BudgetReached("token limit reached")


class Execution:
    """Records one agent run from start to finish, including failures."""

    def __init__(self, llm: LLMClient, org: uuid.UUID, request: uuid.UUID, agent: str, task: str, reason: str = "",
                 attempt: int = 1) -> None:
        self.llm, self.org, self.request, self.agent = llm, org, request, agent
        self.task, self.reason, self.attempt = task, reason, attempt
        self.summary: str | None = None

    async def __aenter__(self) -> "Execution":
        await check_budget(self.org, self.request)
        self._span = tracer.start_as_current_span(f"agent {self.agent}", attributes={"iam.agent": self.agent})
        self._span.__enter__()
        self.started = time.monotonic()
        self.id = await store.start_execution(
            self.org, self.request, self.agent, self.task, self.reason, self.attempt, self.llm.model, PROMPT_VERSION,
            current_trace_id(),
        )
        return self

    async def __aexit__(self, kind: Any, error: BaseException | None, tb: Any) -> None:
        seconds = time.monotonic() - self.started
        status = "failed" if error else "completed"
        try:
            await store.finish_execution(
                self.org, self.request, self.id, self.agent, status=status, duration_ms=round(seconds * 1000),
                summary=self.summary, error=str(error)[:500] if error else None,
            )
            AGENT_SECONDS.labels(self.agent, status).observe(seconds)
        finally:
            self._span.__exit__(kind, error, tb)

    async def ask(self, output: type[T], context: dict[str, Any], *, effort: Effort = "medium",
                  feedback: list[str] | None = None, attempts: int = 2) -> T:
        for attempt in range(1, attempts + 1):
            await check_budget(self.org, self.request)
            try:
                result: LLMResult[T] = await self.llm.complete(
                    LLMRequest(role=self.agent, system=system_prompt(self.agent), task=self.task, context=context,
                               output=output, effort=effort, feedback=feedback or [])
                )
            except LLMError as exc:
                if not exc.retryable or attempt == attempts:
                    raise
                continue
            await store.add_usage(self.org, self.request, self.id, result)
            LLM_TOKENS.labels(self.agent, "input").inc(result.input_tokens)
            LLM_TOKENS.labels(self.agent, "output").inc(result.output_tokens)
            LLM_COST.labels(self.agent).inc(result.cost_usd)
            return result.value
        raise AssertionError("unreachable")


def now() -> datetime:
    return datetime.now(UTC)
