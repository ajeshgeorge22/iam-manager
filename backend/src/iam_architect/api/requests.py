import io
import json
import uuid
import zipfile
from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import distinct, func, select, text, update
from sse_starlette import EventSourceResponse

from iam_architect.api.auth import CurrentUser, Principal, authorize
from iam_architect.api.common import get_request, latest, open_risks, request_summary, version_info
from iam_architect.api.problems import Problem
from iam_architect.core import events
from iam_architect.core.config import settings
from iam_architect.core.hashing import sha256_of
from iam_architect.core.redaction import redact
from iam_architect.core.telemetry import APPROVAL_SECONDS
from iam_architect.db import models as m
from iam_architect.db.session import tenant_session
from iam_architect.governance import audit
from iam_architect.graph.llm_step import now
from iam_architect.graph.state import GRAPH_VERSION

router = APIRouter(prefix="/architecture/requests", tags=["Architecture requests"])

REQUIREMENTS: list[tuple[Any, str]] = [(m.BusinessRequirement, "business"), (m.TechnicalRequirement, "technical")]


class NewRequest(BaseModel):
    text: str = Field(min_length=10, max_length=20_000)


class Answers(BaseModel):
    answers: list[str] = Field(min_length=1, max_length=10)


class DecisionBody(BaseModel):
    version_id: uuid.UUID
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$", description="The hash shown to the reviewer")
    comments: str = Field(default="", max_length=4000)


@router.post("", status_code=201)
async def create(body: NewRequest, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "request.create")
    if not await events.within_limit(f"requests:{user.id}", settings().requests_per_hour, 3600):
        raise Problem(429, "Too many requests", "You have reached the hourly limit for new designs.")
    clean, removed = redact(body.text.strip())
    async with tenant_session(user.organization_id) as session:
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:o))"), {"o": f"number:{user.organization_id}"})
        number = (await session.scalar(select(func.max(m.ArchitectureRequest.number))) or 0) + 1
        row = m.ArchitectureRequest(organization_id=user.organization_id, number=number, requester_id=user.id, title=clean[:80], text=clean, removed_data=removed,
                                    graph_version=GRAPH_VERSION, llm_mode="live" if settings().llm_provider != "scripted" else "scripted")
        session.add(row)
        await session.flush()
        _audit(session, user, "request.create", "request", row.id, removed_data=removed)
        request_id = row.id
    await events.wake_worker(user.organization_id, request_id)
    return {"id": request_id, "reference": f"REQ-{number:04d}", "removed_data": removed}


@router.get("")
async def list_requests(user: CurrentUser, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    await authorize(user, "request.read")
    async with tenant_session(user.organization_id) as session:
        query = select(m.ArchitectureRequest, m.User.display_name).join(m.User, m.User.id == m.ArchitectureRequest.requester_id).order_by(m.ArchitectureRequest.created_at.desc()).limit(min(limit, 200))
        if status:
            query = query.where(m.ArchitectureRequest.status == status)
        rows = (await session.execute(query)).all()
        found = [r.id for r, _ in rows]
        risks = await open_risks(session, found)
        agents: dict[uuid.UUID, list[str]] = {}
        for request_id, agent in await session.execute(select(distinct(m.AgentExecution.request_id), m.AgentExecution.agent).where(m.AgentExecution.request_id.in_(found))):
            agents.setdefault(request_id, []).append(agent)
        return [request_summary(r, name, risks.get(r.id, 0), sorted(set(agents.get(r.id, [])) - {"supervisor"})) for r, name in rows]


@router.get("/{request_id}")
async def read(request_id: uuid.UUID, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "request.read")
    async with tenant_session(user.organization_id) as session:
        r = await get_request(session, request_id)
        requester = await session.get_one(m.User, r.requester_id)
        risks = await open_risks(session, [r.id])
        agents = sorted(set(await session.scalars(select(m.AgentExecution.agent).where(m.AgentExecution.request_id == r.id))) - {"supervisor"})
        requirements = [{"key": x.key, "text": x.text, "kind": kind} for table, kind in REQUIREMENTS
                        for x in await session.scalars(select(table).where(table.request_id == r.id).order_by(table.key))]
        links = [{"source_kind": x.source_kind, "source_id": x.source_id, "relation": x.relation, "target_kind": x.target_kind, "target_id": x.target_id}
                 for x in await session.scalars(select(m.TraceLink).where(m.TraceLink.request_id == r.id))]
        unique = list({tuple(x.values()): x for x in links}.values())
        return {**request_summary(r, requester.display_name, risks.get(r.id, 0), agents), "text": r.text, "domains": r.domains, "constraints": r.constraints, "removed_data": r.removed_data,
                "questions": r.questions if r.status == "needs_input" else [], "clarifications": r.clarifications, "requirements": requirements, "trace_links": unique,
                "is_requester": r.requester_id == user.id}


@router.get("/{request_id}/agents")
async def agents(request_id: uuid.UUID, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "request.read")
    async with tenant_session(user.organization_id) as session:
        await get_request(session, request_id)
        runs = await session.scalars(select(m.AgentExecution).where(m.AgentExecution.request_id == request_id).order_by(m.AgentExecution.created_at))
        calls = await session.scalars(select(m.ToolCall).where(m.ToolCall.request_id == request_id).order_by(m.ToolCall.created_at))
        findings = await session.scalars(select(m.AgentFinding).where(m.AgentFinding.request_id == request_id).order_by(m.AgentFinding.created_at))
        return {
            "executions": [_columns(x, "id agent task reason attempt status model prompt_version input_tokens output_tokens cost_usd duration_ms output_summary trace_id error created_at finished_at") for x in runs],
            "tool_calls": [_columns(x, "id execution_id agent tool allowed reasons status summary duration_ms created_at") for x in calls],
            "findings": [_columns(x, "execution_id agent key statement rationale confidence evidence requirement_keys") for x in findings],
        }


@router.get("/{request_id}/design")
async def design(request_id: uuid.UUID, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        await get_request(session, request_id)
        version = await latest(session, request_id, "design_package")
        if version is None:
            # Show finished parts while the package is still being assembled.
            parts = {}
            for kind in ("architecture", "authentication", "authorization", "governance", "nonhuman", "pam_pki", "modernization"):
                part = await latest(session, request_id, kind)
                if part:
                    parts[kind] = part.content
            return {"complete": False, "version": None, "designs": parts, "resolved_decisions": []}
        return {"complete": True, "version": version_info(version, "Design package", "design_package"), "designs": version.content["designs"], "resolved_decisions": version.content["resolved_decisions"]}


@router.get("/{request_id}/security")
async def security(request_id: uuid.UUID, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        await get_request(session, request_id)
        version = await latest(session, request_id, "security")
        tests = await session.scalars(select(m.PolicyTestResult).where(m.PolicyTestResult.request_id == request_id).order_by(m.PolicyTestResult.created_at))
        return {"assessment": version.content if version else None, "tests": [_columns(t, "id suite status passed failed details sha256 created_at") for t in tests]}


@router.get("/{request_id}/risks")
async def risks(request_id: uuid.UUID, user: CurrentUser) -> list[dict[str, Any]]:
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        await get_request(session, request_id)
        rows = await session.scalars(select(m.RiskEntry).where(m.RiskEntry.request_id == request_id).order_by(m.RiskEntry.key))
        return [_columns(r, "id key title severity likelihood impact mitigation source status") for r in rows]


@router.get("/{request_id}/decisions")
async def decisions(request_id: uuid.UUID, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        await get_request(session, request_id)
        rows = await session.scalars(select(m.ArchitectureDecisionRecord).where(m.ArchitectureDecisionRecord.request_id == request_id).order_by(m.ArchitectureDecisionRecord.number))
        advice = await latest(session, request_id, "advisory")
        return {"records": [_columns(r, "number title context decision consequences") for r in rows], "advice": advice.content if advice else None}


@router.get("/{request_id}/implementation")
async def implementation(request_id: uuid.UUID, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        await get_request(session, request_id)
        version = await latest(session, request_id, "engineering")
        return {"version": version_info(version, "Reference implementation", "engineering") if version else None, "content": version.content if version else None}


@router.get("/{request_id}/artifacts")
async def artifacts(request_id: uuid.UUID, user: CurrentUser) -> list[dict[str, Any]]:
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        await get_request(session, request_id)
        rows = await session.execute(select(m.ArtifactVersion, m.Artifact).join(m.Artifact).where(m.Artifact.request_id == request_id).order_by(m.ArtifactVersion.created_at))
        return [version_info(v, a.name, a.kind) for v, a in rows]


@router.post("/{request_id}/clarifications", status_code=202)
async def clarify(request_id: uuid.UUID, body: Answers, user: CurrentUser) -> dict[str, str]:
    async with tenant_session(user.organization_id) as session:
        r = await get_request(session, request_id)
    await authorize(user, "request.clarify", {"id": str(r.id), "requester_id": str(r.requester_id)})
    async with tenant_session(user.organization_id) as session:
        r = await session.get_one(m.ArchitectureRequest, request_id, with_for_update=True)
        if r.status != "needs_input":
            raise Problem(409, "This request is not waiting for answers")
        if len(body.answers) != len(r.questions):
            raise Problem(422, "Answer every question")
        r.clarifications = [*r.clarifications, *({"question": q, "answer": redact(a[:2000])[0]} for q, a in zip(r.questions, body.answers, strict=True))]
        r.status, r.stage_label, r.pending_resume = "queued", "Resuming", {"answered": len(body.answers)}
        _audit(session, user, "request.clarify", "request", r.id)
    await events.wake_worker(user.organization_id, request_id)
    return {"status": "resuming"}


@router.post("/{request_id}/cancel", status_code=202)
async def cancel(request_id: uuid.UUID, user: CurrentUser) -> dict[str, str]:
    async with tenant_session(user.organization_id) as session:
        r = await get_request(session, request_id)
    await authorize(user, "request.cancel", {"id": str(r.id), "requester_id": str(r.requester_id)})
    async with tenant_session(user.organization_id) as session:
        r = await session.get_one(m.ArchitectureRequest, request_id, with_for_update=True)
        if r.status in ("completed", "rejected", "cancelled"):
            raise Problem(409, "This request has already finished")
        r.status, r.stage_label, r.completed_at = "cancelled", "Cancelled", now()
        await session.execute(update(m.ApprovalRequest).where(m.ApprovalRequest.request_id == request_id, m.ApprovalRequest.status == "pending").values(status="superseded"))
        _audit(session, user, "request.cancel", "request", r.id)
    await events.publish(request_id, "stage", label="Cancelled")
    return {"status": "cancelled"}


async def decide(request_id: uuid.UUID | None, body: DecisionBody, user: Principal, decision: Literal["approved", "rejected", "revise"]) -> dict[str, Any]:
    """Record a human decision about one exact version. The workflow later re-checks it independently."""
    async with tenant_session(user.organization_id) as session:
        version = await session.get(m.ArtifactVersion, body.version_id)
        artifact = await session.get(m.Artifact, version.artifact_id) if version else None
        if version is None or artifact is None or (request_id and artifact.request_id != request_id):
            raise Problem(404, "That version does not exist")
        request = await get_request(session, artifact.request_id)
        editors = list(await session.scalars(select(m.ArtifactVersion.created_by).where(m.ArtifactVersion.artifact_id == artifact.id, m.ArtifactVersion.created_by_kind == "user")))
    await authorize(user, "artifact.approve" if decision == "approved" else "artifact.reject",
                    {"id": str(version.id), "requester_id": str(request.requester_id), "editor_ids": editors})
    async with tenant_session(user.organization_id) as session:
        approval = await session.scalar(select(m.ApprovalRequest).where(m.ApprovalRequest.artifact_version_id == body.version_id).order_by(m.ApprovalRequest.created_at.desc()).limit(1).with_for_update())
        if approval is None or approval.status != "pending":
            raise Problem(409, "This version is not waiting for a decision", "A newer version may exist. Reload and review it.")
        if approval.expires_at < now():
            approval.status = "expired"
            _audit(session, user, "approval.expired", "artifact_version", version.id, decision="refused")
            expired = True
        else:
            expired = False
            if body.sha256 != version.sha256 or sha256_of(version.content) != version.sha256:
                raise Problem(409, "The content you reviewed is not this version", "Reload and review the current content.")
            valid_until = now() + timedelta(hours=settings().approval_valid_hours) if decision == "approved" else None
            record = m.ApprovalRecord(organization_id=user.organization_id, approval_request_id=approval.id, artifact_version_id=version.id, artifact_sha256=version.sha256,
                                      decision=decision, approver_id=user.id, comments=redact(body.comments)[0], valid_until=valid_until)
            session.add(record)
            await session.flush()
            approval.status = decision
            APPROVAL_SECONDS.observe((now() - approval.created_at).total_seconds())
            if approval.purpose == "design":
                row = await session.get_one(m.ArchitectureRequest, artifact.request_id, with_for_update=True)
                if row.status != "awaiting_approval":
                    raise Problem(409, "This request is no longer waiting for approval")
                row.status, row.stage_label, row.pending_resume = "queued", "Decision received", {"record_id": str(record.id)}
            _audit(session, user, f"artifact.{decision}", "artifact_version", version.id, sha256=version.sha256, purpose=approval.purpose, comments=record.comments)
            result = {"record_id": record.id, "decision": decision, "valid_until": valid_until}
    if expired:
        raise Problem(409, "This approval request has expired", "Ask the requester to submit the design again.")
    await events.wake_worker(user.organization_id, artifact.request_id)
    return result


@router.post("/{request_id}/approve")
async def approve(request_id: uuid.UUID, body: DecisionBody, user: CurrentUser) -> dict[str, Any]:
    return await decide(request_id, body, user, "approved")


@router.post("/{request_id}/reject")
async def reject(request_id: uuid.UUID, body: DecisionBody, user: CurrentUser) -> dict[str, Any]:
    return await decide(request_id, body, user, "rejected")


@router.post("/{request_id}/revise")
async def revise(request_id: uuid.UUID, body: DecisionBody, user: CurrentUser) -> dict[str, Any]:
    if not body.comments.strip():
        raise Problem(422, "Say what should change")
    return await decide(request_id, body, user, "revise")


@router.get("/{request_id}/events")
async def stream(request_id: uuid.UUID, user: CurrentUser, http: Request) -> EventSourceResponse:
    await authorize(user, "request.read")
    async with tenant_session(user.organization_id) as session:
        await get_request(session, request_id)

    async def messages() -> Any:
        yield {"event": "ready", "data": "{}"}
        async for data in events.subscribe(request_id):
            if await http.is_disconnected():
                return
            if data:
                yield {"event": "change", "data": data}

    return EventSourceResponse(messages(), ping=15)


@router.get("/{request_id}/export")
async def export(request_id: uuid.UUID, user: CurrentUser) -> Response:
    """ZIP with every latest artifact, the generated files and a manifest of hashes."""
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        r = await get_request(session, request_id)
        rows = (await session.execute(select(m.ArtifactVersion, m.Artifact).join(m.Artifact).where(m.Artifact.request_id == request_id).order_by(m.ArtifactVersion.version))).all()
        newest = {a.kind: (v, a) for v, a in rows}
        records = await session.execute(select(m.ApprovalRecord, m.User.display_name).join(m.User, m.User.id == m.ApprovalRecord.approver_id).join(m.ApprovalRequest, m.ApprovalRequest.id == m.ApprovalRecord.approval_request_id).where(m.ApprovalRequest.request_id == request_id))
        approvals = [{"decision": x.decision, "approver": n, "sha256": x.artifact_sha256, "comments": x.comments, "at": x.created_at.isoformat()} for x, n in records]
        _audit(session, user, "request.export", "request", r.id)
        manifest = {"reference": f"REQ-{r.number:04d}", "title": r.title, "content_source": "scripted model" if r.llm_mode == "scripted" else "live model", "approvals": approvals,
                    "artifacts": [{"kind": k, "version": v.version, "sha256": v.sha256} for k, (v, _) in sorted(newest.items())],
                    "notice": "Synthetic demonstration. Not certified and not a substitute for a security assessment."}
        reference = f"REQ-{r.number:04d}"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2))
        for kind, (v, _) in newest.items():
            if kind == "engineering":
                for f in v.content["files"]:
                    archive.writestr(f"implementation/{f['path']}", f["content"])
            archive.writestr(f"artifacts/{kind}.v{v.version}.json", json.dumps(v.content, indent=2))
            if kind in ("architecture", "authentication", "authorization", "governance", "nonhuman", "pam_pki", "modernization", "security", "advisory"):
                archive.writestr(f"documents/{kind}.md", to_markdown(kind.replace("_", " ").title(), v.content))
    return Response(buffer.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{reference}.zip"'})


def to_markdown(title: str, content: dict[str, Any]) -> str:
    lines = [f"# {title}", "", content["summary"], "", "## Recommendations", ""]
    for r in content["recommendations"]:
        cited = ", ".join(e["source_id"] or "assumption" for e in r["evidence"])
        lines += [f"### {r['key']} {r['statement']}", "", r["rationale"], "", f"Answers: {', '.join(r['requirement_keys']) or 'general'}. Evidence: {cited}.", ""]
    for g in content.get("diagrams", []):
        lines += [f"## {g['title']}", "", "```mermaid", g["mermaid"], "```", ""]
    skip = {"summary", "recommendations", "diagrams", "rego", "files"}
    for key, value in content.items():
        if key in skip or not value:
            continue
        lines += [f"## {key.replace('_', ' ').capitalize()}", ""]
        if isinstance(value, list) and isinstance(value[0], dict):
            columns = list(value[0])
            lines += ["| " + " | ".join(c.replace("_", " ") for c in columns) + " |", "|" + "---|" * len(columns)]
            lines += ["| " + " | ".join(_cell(row.get(c)) for c in columns) + " |" for row in value]
        elif isinstance(value, list):
            lines += [f"- {v}" for v in value]
        else:
            lines.append(_cell(value))
        lines.append("")
    return "\n".join(lines)


def _cell(value: Any) -> str:
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    if isinstance(value, dict):
        return "; ".join(f"{k}: {_cell(v)}" for k, v in value.items())
    return str(value).replace("|", "\\|").replace("\n", " ")


def _columns(row: Any, names: str) -> dict[str, Any]:
    return {n: getattr(row, n) for n in names.split()}


def _audit(session: Any, user: Principal, action: str, kind: str, target: object, decision: str = "done", **details: Any) -> None:
    audit.record(session, user.organization_id, actor_kind="user", actor=user.username, action=action, target_kind=kind, target_id=target, decision=decision, **details)
