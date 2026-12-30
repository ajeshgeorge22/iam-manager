"""Publishes approved policies. It has its own database login and holds the only signing key.

It believes nothing the API says except which version to look at. Everything else is read again:
the approval, the hash of the stored content, the expiry, and the human-written tests.
"""

import asyncio
import hashlib
import json
import os
import re
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
from fastapi import FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, ValidationError
from sqlalchemy import select, update

from iam_architect.core import opa
from iam_architect.core.config import settings
from iam_architect.core.hashing import sha256_of, verify
from iam_architect.core.telemetry import configure
from iam_architect.db import models as m
from iam_architect.db.session import system_session, tenant_session
from iam_architect.governance import audit

log = structlog.get_logger()
BUNDLES = Path(os.environ.get("BUNDLE_DIR", "/bundles"))
KEY = Path(os.environ.get("BUNDLE_KEY_FILE", "/keys/bundle/private.pem"))
POLICIES = Path(settings().policies_dir)
# The lab has one live policy, and it belongs to one organisation.
POLICY_OWNER = "northstar"
CAPABILITIES = "--capabilities=/opt/capabilities.json"
CURRENT = BUNDLES / "retail.tar.gz"

app = FastAPI(title="Promotion service", docs_url=None, redoc_url=None, openapi_url=None)
lock = asyncio.Lock()


class Refused(Exception):
    pass


class Job(BaseModel):
    organization_id: uuid.UUID
    version_id: uuid.UUID | None = None
    actor: str = "release manager"


async def _opa(*args: str, cwd: Path) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec("opa", *args, cwd=cwd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out, _ = await asyncio.wait_for(process.communicate(), 60)
    return process.returncode or 0, out.decode(errors="replace")


async def publish(rego: str, release: dict[str, Any]) -> str:
    """Test, sign and publish. The file is replaced in one step, so OPA never reads half a bundle."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "authz.rego").write_text(rego)
        tests = root / "tests"
        tests.mkdir()
        for test in (POLICIES / "invariants").glob("*_test.rego"):
            (tests / test.name).write_text(test.read_text())
        code, output = await _opa("test", CAPABILITIES, ".", cwd=root)
        if code:
            raise Refused(f"the human-written policy tests failed: {output[-300:]}")
        bundle = root / "bundle"
        (bundle / "retail" / "release").mkdir(parents=True)
        (bundle / "authz.rego").write_text(rego)
        (bundle / "retail" / "release" / "data.json").write_text(json.dumps(release))
        (bundle / ".manifest").write_text(json.dumps({"revision": release["revision"], "roots": ["retail"]}))
        code, output = await _opa("build", CAPABILITIES, "--bundle", "bundle", "--signing-key", str(KEY), "--signing-alg", "RS256", "--output", str(root / "out.tar.gz"), cwd=root)
        if code:
            raise Refused(f"the bundle could not be built: {output[-300:]}")
        data = (root / "out.tar.gz").read_bytes()
    BUNDLES.mkdir(exist_ok=True)
    temporary = BUNDLES / ".retail.tmp"
    temporary.write_bytes(data)
    temporary.replace(CURRENT)
    return release["revision"]


async def confirm(revision: str) -> bool:
    """Ask OPA itself which release it runs, instead of assuming that publishing worked."""
    for _ in range(40):
        try:
            if (await opa.query("retail/release"))["revision"] == revision:
                return True
        except Exception:
            log.debug("release_not_visible_yet")
        await asyncio.sleep(0.5)
    return False


async def baseline(actor: str) -> str:
    rego = (POLICIES / "retail" / "authz.rego").read_text()
    revision = f"baseline-{hashlib.sha256(rego.encode()).hexdigest()[:12]}"
    return await publish(rego, {"revision": revision, "policy_id": "northstar-baseline", "sha256": sha256_of(rego), "released_by": actor, "released_at": datetime.now(UTC).isoformat()})


async def approved(session: Any, version: m.ArtifactVersion, purpose: str) -> m.ApprovalRecord:
    record = await session.scalar(
        select(m.ApprovalRecord).join(m.ApprovalRequest, m.ApprovalRequest.id == m.ApprovalRecord.approval_request_id)
        .where(m.ApprovalRecord.artifact_version_id == version.id, m.ApprovalRequest.purpose == purpose).order_by(m.ApprovalRecord.created_at.desc()).limit(1))
    if record is None or record.decision != "approved":
        raise Refused(f"no {purpose} approval exists for this version")
    if sha256_of(version.content) != version.sha256 or record.artifact_sha256 != version.sha256:
        raise Refused(f"the content changed after the {purpose} approval")
    if record.valid_until is None or record.valid_until < datetime.now(UTC):
        raise Refused(f"the {purpose} approval has expired")
    return record


async def check(session: Any, version_id: uuid.UUID) -> tuple[m.ArtifactVersion, str]:
    policy = await session.get(m.ArtifactVersion, version_id)
    if policy is None or "design_package" not in policy.content:
        raise Refused("this is not a policy version")
    package = await session.get(m.ArtifactVersion, uuid.UUID(policy.content["design_package"]["version_id"]))
    if package is None:
        raise Refused("the approved design was not found")
    release = await approved(session, policy, "promotion")
    design = await approved(session, package, "design")
    if design.approver_id == release.approver_id:
        raise Refused("the approver cannot also promote")
    if package.content["designs"]["authorization"]["rego"] != policy.content["rego"]:
        raise Refused("this policy is not the one in the approved design")
    if not re.search(r"^package retail\.authz$", policy.content["rego"], re.M):
        raise Refused("the policy uses an unexpected package")
    who = await session.scalar(select(m.User.username).where(m.User.id == release.approver_id))
    return policy, str(who)


@app.post("/promote")
async def promote(request: Request, x_signature: str = Header()) -> dict[str, Any]:
    job = await _job(request, x_signature, "promote")
    async with lock:
        try:
            if job.version_id is None:
                raise Refused("no version named")
            async with tenant_session(job.organization_id) as session:
                policy, who = await check(session, job.version_id)
                revision = f"{policy.content['policy_id']}-{policy.sha256[:12]}"
                await publish(policy.content["rego"], {"revision": revision, "policy_id": policy.content["policy_id"], "sha256": policy.sha256, "released_by": who, "released_at": datetime.now(UTC).isoformat()})
        except Refused as exc:
            await _record(job, "refused", str(exc))
            raise HTTPException(409, str(exc)) from exc
        active = await confirm(revision)
        async with tenant_session(job.organization_id) as session:
            await session.execute(update(m.PolicyArtifact).values(attributes={"status": "retired"}).where(m.PolicyArtifact.attributes["status"].astext == "live"))
            await session.execute(update(m.PolicyArtifact).values(attributes={"status": "live"}).where(m.PolicyArtifact.artifact_version_id == job.version_id))
        await _record(job, "promoted" if active else "published, not yet confirmed by OPA", revision)
    return {"revision": revision, "active": active}


@app.post("/rollback")
async def rollback(request: Request, x_signature: str = Header()) -> dict[str, Any]:
    job = await _job(request, x_signature, "rollback")
    async with lock:
        revision = await baseline(job.actor)
        active = await confirm(revision)
        async with tenant_session(job.organization_id) as session:
            await session.execute(update(m.PolicyArtifact).values(attributes={"status": "retired"}).where(m.PolicyArtifact.attributes["status"].astext == "live"))
        await _record(job, "rolled back", revision)
    return {"revision": revision, "active": active}


@app.get("/bundles/retail.tar.gz")
async def bundle(if_none_match: str = Header(default="")) -> Response:
    data = CURRENT.read_bytes()
    tag = f'"{hashlib.sha256(data).hexdigest()}"'
    if if_none_match == tag:
        return Response(status_code=304)
    return Response(data, media_type="application/gzip", headers={"ETag": tag})


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.on_event("startup")
async def start() -> None:
    configure(settings())
    if not CURRENT.exists():
        await baseline("first start")


async def _job(request: Request, signature: str, action: str) -> Job:
    body = await request.body()
    key = settings().promoter_key
    if key is None or not verify(key.get_secret_value(), action.encode() + body, signature):
        raise HTTPException(403, "invalid signature")
    try:
        job = Job.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(422, "invalid job") from exc
    async with system_session() as session:
        slug = await session.scalar(select(m.Organization.slug).where(m.Organization.id == job.organization_id))
    if slug != POLICY_OWNER:
        raise HTTPException(409, "this organisation does not own the live policy")
    return job


async def _record(job: Job, decision: str, detail: str) -> None:
    async with tenant_session(job.organization_id) as session:
        audit.record(session, job.organization_id, actor_kind="system", actor="promotion-service", action="policy.release", target_kind="artifact_version", target_id=job.version_id or "baseline", decision=decision, detail=detail)
