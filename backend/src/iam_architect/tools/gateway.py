"""The only route from an agent to a tool: allowlist, OPA decision, argument checks, record."""

import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx
import structlog
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from iam_architect.core import opa
from iam_architect.db.models import ArchitectureRequest, ToolCall
from iam_architect.db.session import tenant_session
from iam_architect.governance import audit
from iam_architect.knowledge.search import search
from iam_architect.tools import sandbox
from iam_architect.validators.checks import diagram_problems
from iam_architect.validators.waves import order_waves

log = structlog.get_logger()


class ToolDenied(Exception):
    pass


class ToolFailed(Exception):
    pass


@dataclass(frozen=True)
class Caller:
    organization_id: uuid.UUID
    request_id: uuid.UUID
    agent: str
    execution_id: uuid.UUID | None = None


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchArgs(Args):
    query: str = Field(max_length=2000)
    limit: int = Field(default=6, ge=1, le=12)


class NoArgs(Args):
    pass


class DesignArgs(Args):
    design: dict[str, Any]


class PolicyArgs(Args):
    rego: str = Field(max_length=60_000)


class WaveArgs(Args):
    applications: list[dict[str, Any]] = Field(max_length=500)


class DiagramArgs(Args):
    diagrams: list[dict[str, str]] = Field(max_length=30)


class FileArg(Args):
    path: str = Field(pattern=r"^[\w][\w./-]{0,120}$")
    content: str = Field(max_length=100_000)


class SandboxArgs(Args):
    template: str = Field(pattern=r"^(policy|python|terraform)$")
    files: list[FileArg] = Field(max_length=40)


async def _search(caller: Caller, args: SearchArgs) -> tuple[Any, str]:
    async with tenant_session(caller.organization_id) as session:
        found = await search(session, args.query, args.limit)
    return found, f"{len(found)} sources"


async def _read_request(caller: Caller, args: NoArgs) -> tuple[Any, str]:
    async with tenant_session(caller.organization_id) as session:
        request = await session.get_one(ArchitectureRequest, caller.request_id)
        return {"text": request.text, "clarifications": request.clarifications}, "request text"


async def _design_rules(caller: Caller, args: DesignArgs) -> tuple[Any, str]:
    findings = await opa.query("design_rules/findings", args.design)
    return findings, f"{len(findings)} rule findings"


async def _policy_test(caller: Caller, args: PolicyArgs) -> tuple[Any, str]:
    result = await sandbox.run("policy", [{"path": "authz.rego", "content": args.rego}])
    return result, f"{result.status}: {result.passed} passed, {result.failed} failed"


async def _waves(caller: Caller, args: WaveArgs) -> tuple[Any, str]:
    waves = order_waves(args.applications)
    return waves, f"{len(waves)} waves"


async def _diagrams(caller: Caller, args: DiagramArgs) -> tuple[Any, str]:
    problems = [p for d in args.diagrams for p in diagram_problems(d["name"], d["mermaid"])]
    return problems, f"{len(args.diagrams)} diagrams, {len(problems)} problems"


async def _sandbox(caller: Caller, args: SandboxArgs) -> tuple[Any, str]:
    result = await sandbox.run(args.template, [f.model_dump() for f in args.files])
    return result, f"{args.template} {result.status}: {result.passed} passed, {result.failed} failed"


Handler = Callable[[Caller, Any], Awaitable[tuple[Any, str]]]
TOOLS: dict[str, tuple[type[Args], Handler]] = {
    "knowledge.search": (SearchArgs, _search),
    "request.read": (NoArgs, _read_request),
    "design_rules.check": (DesignArgs, _design_rules),
    "policy.test_candidate": (PolicyArgs, _policy_test),
    "dependency.order_waves": (WaveArgs, _waves),
    "diagram.validate": (DiagramArgs, _diagrams),
    "sandbox.run_template": (SandboxArgs, _sandbox),
}


async def call(caller: Caller, tool: str, **arguments: Any) -> Any:
    started = time.monotonic()
    decision = await opa.decide(
        "platform/authz/decision",
        {
            "subject": {"kind": "agent", "agent": caller.agent, "organization_id": str(caller.organization_id)},
            "action": "tool.call",
            "resource": {"tool": tool, "organization_id": str(caller.organization_id)},
        },
    )
    if not decision.allow or tool not in TOOLS:
        await _record(caller, tool, False, decision.reasons or ["unknown tool"], "denied", "", started)
        raise ToolDenied(f"{caller.agent} may not use {tool}")

    schema, handler = TOOLS[tool]
    try:
        args = schema.model_validate(arguments)
        result, summary = await handler(caller, args)
    except (ValidationError, ValueError, KeyError, LookupError, httpx.HTTPError) as exc:
        log.warning("tool_failed", tool=tool, agent=caller.agent, error=str(exc)[:300])
        await _record(caller, tool, True, [], "failed", type(exc).__name__, started)
        raise ToolFailed(f"{tool} failed: {type(exc).__name__}") from exc
    await _record(caller, tool, True, [], "done", summary, started)
    return result


async def _record(
    caller: Caller, tool: str, allowed: bool, reasons: list[str], status: str, summary: str, started: float
) -> None:
    async with tenant_session(caller.organization_id) as session:
        session.add(
            ToolCall(
                organization_id=caller.organization_id,
                request_id=caller.request_id,
                execution_id=caller.execution_id,
                agent=caller.agent,
                tool=tool,
                allowed=allowed,
                reasons=reasons,
                status=status,
                summary=summary,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
        )
        if not allowed:
            audit.record(
                session, caller.organization_id, actor_kind="agent", actor=caller.agent, action="tool.call",
                target_kind="tool", target_id=tool, decision="denied", reasons=reasons, request_id=str(caller.request_id),
            )
