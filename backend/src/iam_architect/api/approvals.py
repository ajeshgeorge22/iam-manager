import uuid
from typing import Any

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import defer

from iam_architect.api.auth import CurrentUser, authorize
from iam_architect.api.common import version_info
from iam_architect.api.problems import Problem
from iam_architect.core import tls
from iam_architect.core.config import settings
from iam_architect.core.hashing import sha256_of, sign
from iam_architect.db import models as m
from iam_architect.db.session import tenant_session
from iam_architect.governance import audit
from iam_architect.graph.llm_step import now

router = APIRouter(tags=["Approvals and promotion"])


class PromoteBody(BaseModel):
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    comments: str = Field(default="", max_length=4000)


async def design_approval(session: Any, request_id: uuid.UUID) -> tuple[m.ApprovalRecord, str] | None:
    row = (
        await session.execute(
            select(m.ApprovalRecord, m.User.display_name)
            .join(m.ApprovalRequest, m.ApprovalRequest.id == m.ApprovalRecord.approval_request_id)
            .join(m.User, m.User.id == m.ApprovalRecord.approver_id)
            .where(m.ApprovalRequest.request_id == request_id, m.ApprovalRequest.purpose == "design", m.ApprovalRecord.decision == "approved")
            .order_by(m.ApprovalRecord.created_at.desc()).limit(1)
        )
    ).first()
    return (row[0], row[1]) if row else None


@router.get("/approvals")
async def approvals(user: CurrentUser, status: str | None = None) -> list[dict[str, Any]]:
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        query = (
            select(m.ApprovalRequest, m.ArtifactVersion, m.Artifact, m.ArchitectureRequest, m.User.display_name)
            .join(m.ArtifactVersion, m.ArtifactVersion.id == m.ApprovalRequest.artifact_version_id)
            .join(m.Artifact, m.Artifact.id == m.ArtifactVersion.artifact_id)
            .join(m.ArchitectureRequest, m.ArchitectureRequest.id == m.ApprovalRequest.request_id)
            .join(m.User, m.User.id == m.ArchitectureRequest.requester_id)
            .options(defer(m.ArtifactVersion.content))  # whole designs, and this list does not show them
            .order_by(m.ApprovalRequest.created_at.desc()).limit(100)
        )
        if status:
            query = query.where(m.ApprovalRequest.status == status)
        rows = (await session.execute(query)).all()
        records = {
            r.approval_request_id: {"decision": r.decision, "approver": name, "comments": r.comments, "at": r.created_at, "valid_until": r.valid_until}
            for r, name in await session.execute(select(m.ApprovalRecord, m.User.display_name).join(m.User, m.User.id == m.ApprovalRecord.approver_id))
        }
        return [
            {"id": a.id, "purpose": a.purpose, "status": "expired" if a.status == "pending" and a.expires_at < now() else a.status, "checks": a.checks,
             "expires_at": a.expires_at, "created_at": a.created_at, "request_id": r.id, "reference": f"REQ-{r.number:04d}", "title": r.title,
             "requester": requester, "requester_id": r.requester_id, "version": version_info(v, art.name, art.kind), "record": records.get(a.id)}
            for a, v, art, r, requester in rows
        ]


@router.get("/artifacts/versions/{version_id}")
async def version(version_id: uuid.UUID, user: CurrentUser) -> dict[str, Any]:
    await authorize(user, "artifact.read")
    async with tenant_session(user.organization_id) as session:
        v = await session.get(m.ArtifactVersion, version_id)
        if v is None:
            raise Problem(404, "That version does not exist")
        artifact = await session.get_one(m.Artifact, v.artifact_id)
        versions = await session.scalars(select(m.ArtifactVersion).where(m.ArtifactVersion.artifact_id == artifact.id).order_by(m.ArtifactVersion.version))
        previous = await session.scalar(select(m.ArtifactVersion).where(m.ArtifactVersion.artifact_id == artifact.id, m.ArtifactVersion.version == v.version - 1))
        return {**version_info(v, artifact.name, artifact.kind), "content": v.content, "previous": previous.content if previous else None,
                "intact": sha256_of(v.content) == v.sha256, "versions": [version_info(x, artifact.name, artifact.kind) for x in versions]}


@router.post("/artifacts/versions/{version_id}/promote")
async def promote(version_id: uuid.UUID, body: PromoteBody, user: CurrentUser) -> dict[str, Any]:
    """Record the release decision, then ask the promotion service, which trusts none of this and checks again."""
    async with tenant_session(user.organization_id) as session:
        v = await session.get(m.ArtifactVersion, version_id)
        artifact = await session.get(m.Artifact, v.artifact_id) if v else None
        if v is None or artifact is None or artifact.kind != "policy":
            raise Problem(404, "That policy version does not exist")
        approved = await design_approval(session, artifact.request_id)
    await authorize(user, "artifact.promote", {"id": str(version_id), "approver_id": str(approved[0].approver_id) if approved else None})
    async with tenant_session(user.organization_id) as session:
        approval = await session.scalar(
            select(m.ApprovalRequest).where(m.ApprovalRequest.artifact_version_id == version_id, m.ApprovalRequest.purpose == "promotion")
            .order_by(m.ApprovalRequest.created_at.desc()).limit(1).with_for_update()
        )
        if approval is None or approval.status not in ("pending", "approved"):
            raise Problem(409, "This policy is not waiting for promotion")
        if body.sha256 != v.sha256:
            raise Problem(409, "The content you reviewed is not this version", "Reload and review the current content.")
        record = await session.scalar(select(m.ApprovalRecord).where(m.ApprovalRecord.approval_request_id == approval.id))
        if record is None:
            record = m.ApprovalRecord(organization_id=user.organization_id, approval_request_id=approval.id, artifact_version_id=version_id, artifact_sha256=v.sha256,
                                      decision="approved", approver_id=user.id, comments=body.comments, valid_until=approval.expires_at)
            session.add(record)
            approval.status = "approved"
        audit.record(session, user.organization_id, actor_kind="user", actor=user.username, action="artifact.promote", target_kind="artifact_version", target_id=version_id,
                     decision="requested", sha256=v.sha256)
    return await _ask_promoter("promote", {"organization_id": str(user.organization_id), "version_id": str(version_id)})


@router.post("/policies/rollback")
async def rollback(user: CurrentUser) -> dict[str, Any]:
    """Return to the human-written baseline."""
    await authorize(user, "artifact.promote", {"id": "northstar-baseline", "approver_id": "baseline"})
    return await _ask_promoter("rollback", {"organization_id": str(user.organization_id), "actor": user.username})


async def _ask_promoter(action: str, document: dict[str, str]) -> dict[str, Any]:
    cfg = settings()
    if cfg.promoter_key is None:
        raise Problem(503, "Promotion is not configured")
    async with httpx.AsyncClient(base_url=cfg.promoter_url, timeout=60, verify=tls.context()) as client:
        request = client.build_request("POST", f"/{action}", json=document)
        request.headers["X-Signature"] = sign(cfg.promoter_key.get_secret_value(), action.encode() + request.content)
        try:
            reply = await client.send(request)
        except httpx.HTTPError as exc:
            raise Problem(503, "The promotion service cannot be reached", "Nothing was changed.") from exc
    if reply.status_code != 200:
        raise Problem(409, "The policy was not promoted", str(reply.json().get("detail", "")))
    return dict(reply.json())
