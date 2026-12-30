"""Database work for the workflow nodes. Each function is one transaction."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from iam_architect.core import events
from iam_architect.core.hashing import sha256_of
from iam_architect.db import models as m
from iam_architect.db.session import tenant_session
from iam_architect.graph.state import Ref
from iam_architect.llm.base import LLMResult

DESIGN_TABLES: dict[str, type[m.DesignRow]] = {
    "architecture": m.ArchitectureDesign,
    "authentication": m.AuthenticationDesign,
    "authorization": m.AuthorizationDesign,
    "governance": m.IdentityGovernanceDesign,
    "nonhuman": m.WorkloadIdentityDesign,
    "pam_pki": m.PrivilegedAccessDesign,
    "modernization": m.ModernizationPlanRow,
    "security": m.SecurityAssessment,
    "engineering": m.ImplementationArtifact,
}


async def save_version(
    session: AsyncSession, org: uuid.UUID, request: uuid.UUID, kind: str, name: str,
    content: dict[str, Any], author: str, author_kind: str = "agent",
) -> Ref:
    """Add an immutable version. Repeating a step with identical content returns the version it already made."""
    artifact = await session.scalar(
        select(m.Artifact).where(m.Artifact.request_id == request, m.Artifact.kind == kind).with_for_update()
    )
    if artifact is None:
        artifact = m.Artifact(organization_id=org, request_id=request, kind=kind, name=name)
        session.add(artifact)
        await session.flush()
    latest = await session.scalar(
        select(m.ArtifactVersion)
        .where(m.ArtifactVersion.artifact_id == artifact.id)
        .order_by(m.ArtifactVersion.version.desc())
        .limit(1)
    )
    digest = sha256_of(content)
    if latest is None or latest.sha256 != digest:
        latest = m.ArtifactVersion(
            organization_id=org, artifact_id=artifact.id, version=(latest.version if latest else 0) + 1,
            schema_version="1", content=content, sha256=digest, created_by_kind=author_kind, created_by=author,
        )
        session.add(latest)
        await session.flush()
    return {
        "artifact_id": str(artifact.id), "version_id": str(latest.id), "version": latest.version, "sha256": digest,
    }


async def load(session: AsyncSession, ref: Ref) -> dict[str, Any]:
    version = await session.get_one(m.ArtifactVersion, uuid.UUID(ref["version_id"]))
    return version.content


async def set_stage(org: uuid.UUID, request: uuid.UUID, stage: int, label: str, **values: Any) -> None:
    async with tenant_session(org) as session:
        await session.execute(
            update(m.ArchitectureRequest)
            .where(m.ArchitectureRequest.id == request)
            .values(stage=stage, stage_label=label, **values)
        )
    await events.publish(request, "stage", label=label)


async def start_execution(
    org: uuid.UUID, request: uuid.UUID, agent: str, task: str, reason: str, attempt: int,
    model: str, prompt_version: str, trace_id: str | None,
) -> uuid.UUID:
    async with tenant_session(org) as session:
        row = m.AgentExecution(
            organization_id=org, request_id=request, agent=agent, task=task, reason=reason, attempt=attempt,
            model=model, prompt_version=prompt_version, trace_id=trace_id,
        )
        session.add(row)
        await session.flush()
        execution = row.id
    await events.publish(request, "agent", agent=agent, status="running")
    return execution


async def finish_execution(
    org: uuid.UUID, request: uuid.UUID, execution: uuid.UUID, agent: str, *, status: str, duration_ms: int,
    summary: str | None = None, error: str | None = None,
) -> None:
    async with tenant_session(org) as session:
        await session.execute(
            update(m.AgentExecution)
            .where(m.AgentExecution.id == execution)
            .values(status=status, duration_ms=duration_ms, output_summary=summary, error=error, finished_at=func.now())
        )
    await events.publish(request, "agent", agent=agent, status=status)


async def add_usage(org: uuid.UUID, request: uuid.UUID, execution: uuid.UUID, result: LLMResult[Any]) -> None:
    used = {"input_tokens": result.input_tokens, "output_tokens": result.output_tokens, "cost_usd": result.cost_usd}
    async with tenant_session(org) as session:
        for table, row_id in ((m.AgentExecution, execution), (m.ArchitectureRequest, request)):
            await session.execute(
                update(table).where(table.id == row_id).values({k: getattr(table, k) + v for k, v in used.items()})
            )


async def save_output(
    org: uuid.UUID, request: uuid.UUID, execution: uuid.UUID, agent: str, title: str, output: dict[str, Any]
) -> Ref:
    async with tenant_session(org) as session:
        ref = await save_version(session, org, request, agent, title, output, agent)
        table = DESIGN_TABLES.get(agent)
        version_id = uuid.UUID(ref["version_id"])
        if table is not None:
            session.add(
                table(  # type: ignore[call-arg]
                      organization_id=org, request_id=request, artifact_version_id=version_id, title=title,
                      summary=output["summary"], attributes={"version": ref["version"], "sha256": ref["sha256"]})
            )
        for item in output["recommendations"]:
            session.add(
                m.AgentFinding(
                    organization_id=org, request_id=request, execution_id=execution, agent=agent, key=item["key"],
                    statement=item["statement"], rationale=item["rationale"], confidence=item["confidence"],
                    evidence=item["evidence"], requirement_keys=item["requirement_keys"],
                )
            )
            for key in item["requirement_keys"]:
                session.add(_link(org, request, "requirement", key, "answered by", "recommendation", item["key"]))
            for evidence in item["evidence"]:
                if evidence["kind"] == "source":
                    session.add(
                        _link(org, request, "recommendation", item["key"], "supported by", "source", evidence["source_id"])
                    )
        if agent == "architecture":
            await session.execute(delete(m.IdentityDomain).where(m.IdentityDomain.request_id == request))
            session.add_all(
                m.IdentityDomain(organization_id=org, request_id=request, name=d["name"], population=d["population"],
                                 assurance=d["assurance"])
                for d in output["domains"]
            )
            session.add(
                m.ArchitectureRoadmap(organization_id=org, request_id=request, artifact_version_id=version_id,
                                      title="Roadmap", summary=f"{len(output['roadmap'])} stages",
                                      attributes={"items": output["roadmap"]})
            )
        return ref


def _link(org: uuid.UUID, request: uuid.UUID, sk: str, sid: str, relation: str, tk: str, tid: str) -> m.TraceLink:
    return m.TraceLink(organization_id=org, request_id=request, source_kind=sk, source_id=sid, relation=relation,
                       target_kind=tk, target_id=tid)


async def save_security(org: uuid.UUID, request: uuid.UUID, assessment: dict[str, Any], ref: Ref) -> None:
    """Replace the current risk register. Earlier assessments remain as artifact versions."""
    async with tenant_session(org) as session:
        session.add(
            m.ThreatModel(organization_id=org, request_id=request, artifact_version_id=uuid.UUID(ref["version_id"]),
                          title="STRIDE threat model", summary=f"{len(assessment['threats'])} threats",
                          attributes={"threats": assessment["threats"]})
        )
        await session.execute(delete(m.RiskEntry).where(m.RiskEntry.request_id == request))
        for finding in assessment["findings"]:
            session.add(
                m.RiskEntry(organization_id=org, request_id=request, key=finding["key"], title=finding["title"],
                            severity=finding["severity"], likelihood="medium", impact=finding["severity"],
                            mitigation=finding["recommendation"], source=finding["source"])
            )
            session.add(_link(org, request, "finding", finding["key"], "affects", "agent design", finding["affected_agent"]))


async def running_executions_interrupted(org: uuid.UUID, request: uuid.UUID) -> None:
    async with tenant_session(org) as session:
        await session.execute(
            update(m.AgentExecution)
            .where(m.AgentExecution.request_id == request, m.AgentExecution.status == "running")
            .values(status="interrupted", error="the worker stopped; the step was run again", finished_at=datetime.now(UTC))
        )
