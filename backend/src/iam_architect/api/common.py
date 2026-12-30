import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from iam_architect.api.problems import Problem
from iam_architect.db import models as m


async def get_request(session: AsyncSession, request_id: uuid.UUID) -> m.ArchitectureRequest:
    row = await session.get(m.ArchitectureRequest, request_id)
    if row is None:
        raise Problem(404, "Request not found")
    return row


async def latest(session: AsyncSession, request_id: uuid.UUID, kind: str) -> m.ArtifactVersion | None:
    return await session.scalar(
        select(m.ArtifactVersion).join(m.Artifact, m.Artifact.id == m.ArtifactVersion.artifact_id)
        .where(m.Artifact.request_id == request_id, m.Artifact.kind == kind)
        .order_by(m.ArtifactVersion.version.desc()).limit(1)
    )


async def open_risks(session: AsyncSession, request_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(m.RiskEntry.request_id, func.count()).where(
            m.RiskEntry.request_id.in_(request_ids), m.RiskEntry.severity.in_(["high", "critical"]), m.RiskEntry.status == "open")
        .group_by(m.RiskEntry.request_id)
    )
    return {request_id: count for request_id, count in rows}


def request_summary(r: m.ArchitectureRequest, requester: str, risks: int, agents: list[str]) -> dict[str, Any]:
    return {
        "id": r.id, "reference": f"REQ-{r.number:04d}", "title": r.title, "status": r.status, "stage": r.stage, "stage_label": r.stage_label,
        "requester": requester, "requester_id": r.requester_id, "high_risks": risks, "agents": agents, "llm_mode": r.llm_mode, "cost_usd": round(r.cost_usd, 4),
        "tokens": r.input_tokens + r.output_tokens, "created_at": r.created_at, "updated_at": r.updated_at, "completed_at": r.completed_at, "error": r.error,
    }


def version_info(v: m.ArtifactVersion, name: str, kind: str) -> dict[str, Any]:
    return {"version_id": v.id, "artifact_id": v.artifact_id, "name": name, "kind": kind, "version": v.version, "sha256": v.sha256,
            "created_by": v.created_by, "created_by_kind": v.created_by_kind, "created_at": v.created_at}
