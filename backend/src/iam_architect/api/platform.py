"""Dashboard, policies, agent registry, audit trail, lab and status."""

import asyncio
import json
import time
import uuid
from collections import Counter
from datetime import timedelta
from typing import Any, Literal

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select, text

from iam_architect.agents.registry import SPECIALISTS
from iam_architect.api.auth import CurrentUser, authorize
from iam_architect.api.common import version_info
from iam_architect.api.problems import Problem
from iam_architect.core import events, opa, tls
from iam_architect.core.config import settings
from iam_architect.core.hashing import sign
from iam_architect.db import models as m
from iam_architect.db.session import system_session, tenant_session
from iam_architect.governance import audit
from iam_architect.graph.llm_step import now
from iam_architect.tools import sandbox

router = APIRouter()

# Which dependency each tool reaches, for the live map.
TOOL_TARGET = {"knowledge.search": "knowledge", "request.read": "database", "design_rules.check": "opa", "policy.test_candidate": "sandbox",
               "sandbox.run_template": "sandbox", "dependency.order_waves": "validators", "diagram.validate": "validators"}


@router.get("/me", tags=["Account"])
async def me(user: CurrentUser) -> dict[str, Any]:
    async with tenant_session(user.organization_id) as session:
        org = await session.get_one(m.Organization, user.organization_id)
    return {"id": user.id, "username": user.username, "name": user.name, "roles": user.roles, "organization": org.name, "llm_mode": "scripted" if settings().llm_provider == "scripted" else "live",
            "lab": settings().lab_key is not None}


# --- Dashboard --------------------------------------------------------------------


@router.get("/dashboard/summary", tags=["Dashboard"])
async def dashboard(user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "dashboard.read")
    day = now() - timedelta(hours=24)
    soon = now() + timedelta(days=14)
    async with tenant_session(user.organization_id) as s:
        statuses: dict[str, int] = {k: v for k, v in await s.execute(select(m.ArchitectureRequest.status, func.count()).group_by(m.ArchitectureRequest.status))}
        severities: dict[str, int] = {k: v for k, v in await s.execute(select(m.RiskEntry.severity, func.count()).where(m.RiskEntry.status == "open").group_by(m.RiskEntry.severity))}
        pending = (await s.execute(
            select(m.ApprovalRequest, m.ArchitectureRequest).join(m.ArchitectureRequest, m.ArchitectureRequest.id == m.ApprovalRequest.request_id)
            .where(m.ApprovalRequest.status == "pending", m.ApprovalRequest.expires_at > now()).order_by(m.ApprovalRequest.created_at))).all()
        waiting = list(await s.scalars(select(m.ArchitectureRequest).where(m.ArchitectureRequest.status.in_(["needs_input", "needs_attention"])).order_by(m.ArchitectureRequest.updated_at.desc()).limit(6)))
        expiring = list(await s.scalars(select(m.RegisteredAgent).where(m.RegisteredAgent.status == "active", m.RegisteredAgent.expires_at < soon)))
        proposed = list(await s.scalars(select(m.RegisteredAgent).where(m.RegisteredAgent.status == "requested")))
        calls = (await s.execute(select(m.ToolCall.agent, m.ToolCall.tool, m.ToolCall.allowed, func.count()).where(m.ToolCall.created_at > day).group_by(m.ToolCall.agent, m.ToolCall.tool, m.ToolCall.allowed))).all()
        runs = (await s.execute(
            select(m.AgentExecution.agent, func.count(), func.avg(m.AgentExecution.duration_ms), func.sum(case((m.AgentExecution.status == "failed", 1), else_=0)),
                   func.sum(m.AgentExecution.input_tokens + m.AgentExecution.output_tokens), func.sum(m.AgentExecution.cost_usd), func.max(m.AgentExecution.created_at),
                   func.sum(case((m.AgentExecution.status == "running", 1), else_=0))).group_by(m.AgentExecution.agent))).all()
        daily = (await s.execute(text(
            "SELECT d::date AS day, coalesce(r.n, 0) AS requests, coalesce(t.allowed, 0) AS allowed, coalesce(t.denied, 0) AS denied"
            " FROM generate_series(current_date - 13, current_date, interval '1 day') d"
            " LEFT JOIN (SELECT created_at::date AS day, count(*) AS n FROM app.architecture_requests WHERE created_at >= current_date - 13 GROUP BY 1) r ON r.day = d::date"
            " LEFT JOIN (SELECT created_at::date AS day, count(*) FILTER (WHERE allowed) AS allowed, count(*) FILTER (WHERE NOT allowed) AS denied"
            " FROM app.tool_calls WHERE created_at >= current_date - 13 GROUP BY 1) t ON t.day = d::date ORDER BY 1"))).mappings().all()
        tests = (await s.execute(select(func.coalesce(func.sum(m.PolicyTestResult.passed), 0), func.coalesce(func.sum(m.PolicyTestResult.failed), 0)))).one()
        registry_active = await s.scalar(select(func.count()).select_from(m.RegisteredAgent).where(m.RegisteredAgent.status == "active"))

    edges = Counter[tuple[str, str, bool]]()
    for agent, tool, allowed, count in calls:
        edges[(agent, TOOL_TARGET.get(tool, "validators"), allowed)] += count
    by_agent = {r[0]: r for r in runs}
    agents = [
        {"name": n, "title": t, "runs": r[1] if (r := by_agent.get(n)) else 0, "average_ms": round(r[2] or 0) if r else 0, "failed": r[3] if r else 0, "tokens": r[4] if r else 0,
         "cost_usd": round(r[5], 4) if r else 0, "last_run": r[6] if r else None, "running": bool(r and r[7]),
         "tool_calls": sum(c for a, _, ok, c in calls if a == n and ok), "denied_calls": sum(c for a, _, ok, c in calls if a == n and not ok)}
        for n, t in [("supervisor", "Supervisor"), *((x.name, x.title) for x in SPECIALISTS.values())]
    ]
    attention: list[dict[str, Any]] = [{"kind": "approval" if a.purpose == "design" else "promotion", "title": r.title, "reference": f"REQ-{r.number:04d}", "request_id": r.id, "since": a.created_at,
                  "detail": "Design package waits for a security reviewer" if a.purpose == "design" else "Tested policy waits for a release manager"} for a, r in pending]
    attention += [{"kind": r.status, "title": r.title, "reference": f"REQ-{r.number:04d}", "request_id": r.id, "since": r.updated_at,
                   "detail": "The supervisor asked a question" if r.status == "needs_input" else (r.error or "Stopped")} for r in waiting]
    attention += [{"kind": "agent_request", "title": a.name, "reference": "Agent registry", "request_id": None, "since": a.created_at, "detail": "New agent waits for a second person"} for a in proposed]
    attention += [{"kind": "agent_expiring", "title": a.name, "reference": "Agent registry", "request_id": None, "since": a.expires_at, "detail": "Registration ends soon"} for a in expiring]
    return {
        "counts": {"running": statuses.get("running", 0) + statuses.get("queued", 0), "needs_input": statuses.get("needs_input", 0), "pending_approvals": len(pending), "completed": statuses.get("completed", 0),
                   "total": sum(statuses.values()), "high_risks": severities.get("high", 0) + severities.get("critical", 0), "critical_risks": severities.get("critical", 0),
                   "registered_agents": registry_active, "tool_calls_24h": sum(c[3] for c in calls), "denied_24h": sum(c[3] for c in calls if not c[2]), "tests_passed": tests[0], "tests_failed": tests[1]},
        "statuses": statuses, "severities": severities, "attention": attention, "agents": agents,
        "edges": [{"agent": a, "target": t, "allowed": ok, "count": c} for (a, t, ok), c in edges.items()],
        "daily": [dict(d) for d in daily],
    }


# --- Integrations -----------------------------------------------------------------


@router.get("/integrations", tags=["Dashboard"])
async def integrations(user: CurrentUser) -> list[dict[str, Any]]:
    await authorize(user, "dashboard.read")
    cfg = settings()

    async def reach(url: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=2, verify=tls.context()) as client:
                return (await client.get(url)).status_code == 200
        except httpx.HTTPError:
            return False

    async def lab() -> dict[str, bool]:
        try:
            async with httpx.AsyncClient(timeout=6) as client:
                return dict((await client.get(f"{cfg.lab_url}/status")).json())
        except (httpx.HTTPError, ValueError):
            return {}

    async def database() -> bool:
        async with system_session() as session:
            return bool(await session.scalar(text("SELECT 1")))

    inside = await lab() if cfg.lab_key else {}
    kc, pg, rd, policy, box, promoter = await asyncio.gather(
        reach(cfg.oidc_jwks_url), database(), events.healthy(), opa.healthy(), reach(f"{cfg.sandbox_url}/health"), reach(f"{cfg.promoter_url}/health"))

    def live(ok: bool | None) -> str:
        return "Live" if ok else "Offline"

    platform = [
        {"name": "Keycloak", "key": "keycloak", "use": "Sign-in and tokens", "status": live(kc)},
        {"name": "Open Policy Agent", "key": "opa", "use": "Every authorization decision", "status": live(policy)},
        {"name": "PostgreSQL", "key": "database", "use": "Records, checkpoints, audit", "status": live(pg)},
        {"name": "Redis", "key": "redis", "use": "Sessions and live progress", "status": live(rd)},
        {"name": "Sandbox", "key": "sandbox", "use": "Runs generated code without network", "status": live(box)},
        {"name": "Promotion service", "key": "promoter", "use": "Signs approved policy bundles", "status": live(promoter)},
        {"name": "Knowledge base", "key": "knowledge", "use": "Sources with citations", "status": live(pg)},
        {"name": "Language model", "key": "llm", "use": "Prepared answers, no provider called" if cfg.llm_provider == "scripted" else cfg.llm_model, "status": "Simulated" if cfg.llm_provider == "scripted" else "Live"},
    ]
    lab_parts = [
        {"name": "SPIRE", "key": "spire", "use": "Attested workload identity", "status": live(inside.get("spire"))},
        {"name": "Vault", "key": "vault", "use": "Short-lived database credentials and certificates", "status": live(inside.get("vault"))},
        {"name": "Inventory API", "key": "inventory", "use": "Sample protected service", "status": live(inside.get("inventory"))},
        {"name": "HR system", "key": "hr", "use": "Invented joiner, mover and leaver events", "status": "Simulated" if inside.get("lifecycle") else "Offline"},
    ]
    return [*platform, *lab_parts] if cfg.lab_key else platform


# --- Policies ---------------------------------------------------------------------


class ValidateBody(BaseModel):
    rego: str = Field(min_length=10, max_length=60_000)


class SimulateBody(BaseModel):
    input: dict[str, Any]
    # Left empty, the question goes to the policy that is live now.
    version_id: uuid.UUID | None = None


@router.get("/policies", tags=["Policies"])
async def policies(user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "policy.read")
    async with tenant_session(user.organization_id) as session:
        rows = (await session.execute(
            select(m.PolicyArtifact, m.ArtifactVersion, m.ArchitectureRequest, m.ApprovalRequest)
            .join(m.ArtifactVersion, m.ArtifactVersion.id == m.PolicyArtifact.artifact_version_id).join(m.ArchitectureRequest, m.ArchitectureRequest.id == m.PolicyArtifact.request_id)
            .outerjoin(m.ApprovalRequest, m.ApprovalRequest.artifact_version_id == m.ArtifactVersion.id).order_by(m.PolicyArtifact.created_at.desc()))).all()
        found = [{"version": version_info(v, p.title, "policy"), "policy_id": p.title, "change_note": p.summary, "status": p.attributes.get("status", "candidate"), "rego": v.content["rego"],
                  "request_id": r.id, "reference": f"REQ-{r.number:04d}", "approval_status": a.status if a else None, "checks": a.checks if a else []} for p, v, r, a in rows]
    return {"live": await live_policy(), "candidates": found}


async def live_policy() -> dict[str, Any]:
    try:
        return {"available": True, "policy_id": await opa.query("retail/authz/policy_id"), "release": await opa.query("retail/release")}
    except (httpx.HTTPError, LookupError):
        return {"available": False, "policy_id": None, "release": None}


@router.post("/policies/validate", tags=["Policies"])
async def validate(body: ValidateBody, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "policy.validate")
    result = await sandbox.run("policy", [{"path": "authz.rego", "content": body.rego}])
    return result.model_dump()


@router.post("/policies/simulate", tags=["Policies"])
async def simulate(body: SimulateBody, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "policy.simulate")
    started = time.perf_counter()
    if body.version_id is None:
        decision = await opa.decide("retail/authz/decision", body.input)
        return {"source": "live policy", "allow": decision.allow, "reasons": decision.reasons, "available": decision.available, "milliseconds": round((time.perf_counter() - started) * 1000, 1)}
    async with tenant_session(user.organization_id) as session:
        v = await session.get(m.ArtifactVersion, body.version_id)
    if v is None or "rego" not in v.content:
        raise Problem(404, "That policy version does not exist")
    result = await sandbox.run("evaluate", [{"path": "authz.rego", "content": v.content["rego"]}, {"path": "input.json", "content": json.dumps(body.input)}])
    if result.status != "passed":
        raise Problem(503, "The simulation did not run", result.output[:300])
    answer = result.details[0]
    return {"source": f"{v.content['policy_id']} in the sandbox", "allow": answer["allow"], "reasons": answer["reasons"], "available": True, "milliseconds": round((time.perf_counter() - started) * 1000, 1)}


# --- Agent registry ---------------------------------------------------------------


class AgentScope(BaseModel):
    resource: str = Field(max_length=80)
    actions: list[str] = Field(min_length=1, max_length=10)
    stores: list[str] = Field(min_length=1, max_length=50)


class NewAgent(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{2,40}$")
    owner: str = Field(min_length=3, max_length=120)
    owner_account: str = Field(pattern=r"^[\w.@+-]{2,120}$")
    purpose: str = Field(min_length=10, max_length=500)
    scopes: list[AgentScope] = Field(min_length=1, max_length=5)
    days_valid: int = Field(ge=1, le=365)


@router.get("/agents/registry", tags=["Agent registry"])
async def registry(user: CurrentUser) -> list[dict[str, Any]]:
    await authorize(user, "registry.read")
    async with tenant_session(user.organization_id) as session:
        names = {i: n for i, n in await session.execute(select(m.User.id, m.User.display_name))}
        rows = await session.scalars(select(m.RegisteredAgent).order_by(m.RegisteredAgent.name))
        return [{"id": a.id, "name": a.name, "spiffe_id": a.spiffe_id, "owner": a.owner, "owner_account": a.owner_account, "purpose": a.purpose, "scopes": a.scopes, "delegation": a.delegation, "credential_reference": a.credential_reference,
                 "status": "expired" if a.status == "active" and a.expires_at < now() else a.status, "expires_at": a.expires_at, "proposer": names.get(a.proposer_id), "proposer_id": a.proposer_id,
                 "decided_by": names.get(a.decided_by) if a.decided_by else None, "updated_at": a.updated_at} for a in rows]


@router.post("/agents/registry", status_code=201, tags=["Agent registry"])
async def propose_agent(body: NewAgent, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "registry.propose")
    spiffe_id = f"spiffe://{settings().spiffe_trust_domain}/agent/{body.name}"
    async with tenant_session(user.organization_id) as session:
        if await session.scalar(select(m.RegisteredAgent.id).where(m.RegisteredAgent.name == body.name)):
            raise Problem(409, "An agent with this name exists", "Every agent needs its own identity.")
        row = m.RegisteredAgent(organization_id=user.organization_id, name=body.name, spiffe_id=spiffe_id, owner=body.owner, owner_account=body.owner_account, purpose=body.purpose, scopes=[s.model_dump() for s in body.scopes],
                                credential_reference="SPIRE workload entry, 5 minute JWT-SVID", expires_at=now() + timedelta(days=body.days_valid), proposer_id=user.id)
        session.add(row)
        await session.flush()
        _audit(session, user, "registry.propose", row, scopes=row.scopes)
        return {"id": row.id, "status": row.status, "spiffe_id": spiffe_id}


class NewOwner(BaseModel):
    owner: str = Field(min_length=3, max_length=120)
    owner_account: str = Field(pattern=r"^[\w.@+-]{2,120}$")


@router.post("/agents/registry/{agent_id}/owner", tags=["Agent registry"])
async def new_owner(agent_id: uuid.UUID, body: NewOwner, user: CurrentUser) -> dict[str, str]:
    """A suspended agent gets a new owner. A security reviewer must then approve it again."""
    await authorize(user, "registry.propose")
    async with tenant_session(user.organization_id) as session:
        row = await session.get(m.RegisteredAgent, agent_id, with_for_update=True)
        if row is None:
            raise Problem(404, "Agent not found")
        if row.status != "suspended":
            raise Problem(409, f"This agent is {row.status}", "Only a suspended agent can get a new owner here.")
        old = row.owner_account
        row.owner, row.owner_account, row.status, row.proposer_id, row.decided_by = body.owner, body.owner_account, "requested", user.id, None
        _audit(session, user, "registry.new_owner", row, owner_account=body.owner_account, previous_owner_account=old)
    return {"status": "requested"}


@router.post("/agents/registry/{agent_id}/{decision}", tags=["Agent registry"])
async def decide_agent(agent_id: uuid.UUID, decision: Literal["approve", "reject", "revoke"], user: CurrentUser) -> dict[str, str]:
    async with tenant_session(user.organization_id) as session:
        row = await session.get(m.RegisteredAgent, agent_id)
        if row is None:
            raise Problem(404, "Agent not found")
    await authorize(user, "registry.revoke" if decision == "revoke" else "registry.approve", {"id": str(agent_id), "proposer_id": str(row.proposer_id)})
    needed, new = {"approve": ({"requested"}, "active"), "reject": ({"requested"}, "rejected"), "revoke": ({"active", "suspended"}, "revoked")}[decision]
    async with tenant_session(user.organization_id) as session:
        row = await session.get_one(m.RegisteredAgent, agent_id, with_for_update=True)
        if row.status not in needed:
            raise Problem(409, f"This agent is {row.status}")
        row.status, row.decided_by = new, user.id
        _audit(session, user, f"registry.{decision}", row)
    return {"status": new}


def _audit(session: Any, user: Any, action: str, row: m.RegisteredAgent, **details: Any) -> None:
    audit.record(session, user.organization_id, actor_kind="user", actor=user.username, action=action, target_kind="registered_agent", target_id=row.name, **details)


# --- Audit ------------------------------------------------------------------------


@router.get("/audit/events", tags=["Audit"])
async def audit_events(user: CurrentUser, action: str | None = None, target: str | None = None, before: int | None = None, limit: int = 100) -> list[dict[str, Any]]:
    await authorize(user, "audit.read")
    async with tenant_session(user.organization_id) as session:
        query = select(m.AuditEvent).order_by(m.AuditEvent.seq.desc()).limit(min(limit, 500))
        if action:
            query = query.where(m.AuditEvent.action.startswith(action, autoescape=True))
        if target:
            query = query.where(m.AuditEvent.target_id == target)
        if before:
            query = query.where(m.AuditEvent.seq < before)
        return [{"seq": e.seq, "actor_kind": e.actor_kind, "actor": e.actor, "action": e.action, "target_kind": e.target_kind, "target_id": e.target_id, "decision": e.decision,
                 "details": e.details, "trace_id": e.trace_id, "occurred_at": e.occurred_at, "hash": e.hash} for e in await session.scalars(query)]


@router.get("/audit/verify", tags=["Audit"])
async def audit_verify(user: CurrentUser) -> dict[str, Any]:
    """Recompute the hash chain in the database."""
    await authorize(user, "audit.read")
    async with tenant_session(user.organization_id) as session:
        checked, broken = (await session.execute(text("SELECT checked, first_broken FROM audit.verify()"))).one()
    return {"checked": checked, "intact": broken is None, "first_broken": broken}


# --- Identity lab and evaluations ----------------------------------------------------


@router.get("/evaluations", tags=["Identity lab"])
async def evaluations(user: CurrentUser, suite: str | None = None) -> list[dict[str, Any]]:
    """The latest run of every suite."""
    await authorize(user, "lab.read")
    async with tenant_session(user.organization_id) as session:
        newest = select(m.EvaluationResult.suite, m.EvaluationResult.run_id).distinct(m.EvaluationResult.suite).order_by(m.EvaluationResult.suite, m.EvaluationResult.created_at.desc()).subquery()
        query = select(m.EvaluationResult).join(newest, (newest.c.suite == m.EvaluationResult.suite) & (newest.c.run_id == m.EvaluationResult.run_id)).order_by(m.EvaluationResult.suite, m.EvaluationResult.id)
        if suite:
            query = query.where(m.EvaluationResult.suite == suite)
        return [{"id": e.id, "suite": e.suite, "run_id": e.run_id, "name": e.name, "status": e.status, "integration": e.integration, "detail": e.detail, "evidence": e.evidence,
                 "duration_ms": e.duration_ms, "created_at": e.created_at} for e in await session.scalars(query)]


@router.post("/lab/demos/{demo}/run", tags=["Identity lab"])
async def run_demo(demo: Literal["authorization", "agent", "lifecycle"], user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "lab.read")
    cfg = settings()
    if cfg.lab_key is None:
        raise Problem(503, "The identity lab is not configured")
    if not await events.within_limit(f"lab:{user.id}", 10, 60):
        raise Problem(429, "Too many demo runs", "Wait a minute and try again.")
    path = f"/demos/{demo}"
    try:
        async with httpx.AsyncClient(base_url=cfg.lab_url, timeout=90) as client:
            reply = await client.post(path, headers={"X-Signature": sign(cfg.lab_key.get_secret_value(), path.encode())})
            reply.raise_for_status()
    except httpx.HTTPError as exc:
        raise Problem(503, "The identity lab is not running", "Start it with: python scripts/dev.py up --lab") from exc
    async with tenant_session(user.organization_id) as session:
        audit.record(session, user.organization_id, actor_kind="user", actor=user.username, action="lab.run", target_kind="demo", target_id=demo)
    return dict(reply.json())


@router.get("/knowledge", tags=["Knowledge"])
async def knowledge(user: CurrentUser) -> list[dict[str, Any]]:
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        rows = await session.execute(select(m.KnowledgeDocument, func.count(m.KnowledgeChunk.id)).join(m.KnowledgeChunk).group_by(m.KnowledgeDocument.id).order_by(m.KnowledgeDocument.source_id))
        return [{"source_id": d.source_id, "title": d.title, "version": d.version, "url": d.url, "private": d.organization_id is not None, "synthetic": d.synthetic, "sections": n} for d, n in rows]
