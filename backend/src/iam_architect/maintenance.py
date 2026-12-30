"""Regular jobs. Each one runs, reports as JSON and ends; a failed job ends with an error code.

  python -m iam_architect.maintenance directory        suspend agents whose owner no longer has an active account
  python -m iam_architect.maintenance retention        remove closed requests older than RETENTION_DAYS
  python -m iam_architect.maintenance anchor           check the audit chain and sign its current end
  python -m iam_architect.maintenance verify-anchors   compare the database with every anchor signed so far
"""

import asyncio
import base64
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import structlog
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from sqlalchemy import select, text, update

from iam_architect.core import tls
from iam_architect.core.config import settings
from iam_architect.core.hashing import canonical
from iam_architect.core.telemetry import configure
from iam_architect.db import models as m
from iam_architect.db.session import engine, system_session, tenant_session
from iam_architect.governance import audit

log = structlog.get_logger()
CLOSED = ("completed", "rejected", "cancelled", "needs_attention")


class Problem(Exception):
    pass


async def _organizations() -> list[m.Organization]:
    async with system_session() as session:
        return list(await session.scalars(select(m.Organization).order_by(m.Organization.slug)))


# --- Owners -----------------------------------------------------------------------


async def _active_account(http: httpx.AsyncClient, admin: str, account: str) -> bool:
    """False only when the directory clearly says so. Any other answer raises, and nothing is suspended."""
    reply = await http.get(f"{admin}/users", params={"username": account, "exact": "true"})
    reply.raise_for_status()
    found = [u for u in reply.json() if u["username"].lower() == account.lower()]
    return bool(found) and found[0]["enabled"] is True


async def directory() -> dict[str, Any]:
    cfg = settings()
    if not cfg.directory_url or not cfg.directory_client_secret:
        raise Problem("DIRECTORY_URL and DIRECTORY_CLIENT_SECRET are needed")
    base, realm = cfg.directory_url.rstrip("/").rsplit("/realms/", 1)
    checked, suspended, unknown = 0, [], []
    async with httpx.AsyncClient(timeout=10, verify=tls.context()) as http:
        reply = await http.post(f"{cfg.directory_url}/protocol/openid-connect/token", data={
            "grant_type": "client_credentials", "scope": cfg.directory_scope, "client_id": cfg.directory_client_id, "client_secret": cfg.directory_client_secret.get_secret_value()})
        reply.raise_for_status()
        http.headers["Authorization"] = f"Bearer {reply.json()['access_token']}"
        for org in await _organizations():
            async with tenant_session(org.id) as session:
                agents = list(await session.scalars(select(m.RegisteredAgent).where(m.RegisteredAgent.status == "active")))
            for agent in agents:
                if not agent.owner_account:
                    unknown.append(agent.name)
                    continue
                checked += 1
                if await _active_account(http, f"{base}/admin/realms/{realm}", agent.owner_account):
                    continue
                async with tenant_session(org.id) as session:
                    await session.execute(update(m.RegisteredAgent).where(m.RegisteredAgent.id == agent.id, m.RegisteredAgent.status == "active").values(status="suspended"))
                    audit.record(session, org.id, actor_kind="system", actor="maintenance", action="registry.suspend", target_kind="registered_agent", target_id=agent.name,
                                 reason="the owner has no active account", owner_account=agent.owner_account)
                suspended.append(agent.name)
    return {"checked": checked, "suspended": suspended, "without_owner_account": unknown}


# --- Retention --------------------------------------------------------------------


async def retention() -> dict[str, Any]:
    days = settings().retention_days
    if days <= 0:
        return {"removed": 0, "note": "RETENTION_DAYS is 0, so nothing is removed"}
    limit, removed = datetime.now(UTC) - timedelta(days=days), 0
    live = select(m.PolicyArtifact.request_id).where(m.PolicyArtifact.attributes["status"].astext == "live")
    for org in await _organizations():
        async with tenant_session(org.id) as session:
            old = list(await session.execute(select(m.ArchitectureRequest.id, m.ArchitectureRequest.number).where(
                m.ArchitectureRequest.status.in_(CLOSED), m.ArchitectureRequest.updated_at < limit, m.ArchitectureRequest.id.not_in(live))))
        for request_id, number in old:
            async with tenant_session(org.id) as session:
                evidence = await session.scalar(text("SELECT app.purge_request(:id)"), {"id": request_id})
                audit.record(session, org.id, actor_kind="system", actor="maintenance", action="request.purge", target_kind="architecture_request", target_id=request_id,
                             reference=f"REQ-{number:04d}", retention_days=days, removed_versions=evidence)
            removed += 1
    return {"removed": removed, "older_than_days": days}


# --- Anchors ----------------------------------------------------------------------


def _key() -> Ed25519PrivateKey:
    path = settings().anchor_key_file
    if not path:
        raise Problem("ANCHOR_KEY_FILE is needed")
    key = load_pem_private_key(Path(path).read_bytes(), None)
    if not isinstance(key, Ed25519PrivateKey):
        raise Problem("the anchor key must be an Ed25519 key")
    return key


def _file() -> Path:
    if not settings().anchor_dir:
        raise Problem("ANCHOR_DIR is needed")
    return Path(settings().anchor_dir or "") / "anchors.jsonl"


async def anchor() -> dict[str, Any]:
    """The database alone cannot show that its newest records were cut off. A signed copy of the chain's end outside it can."""
    await verify_anchors()
    key, lines = _key(), []
    for org in await _organizations():
        async with tenant_session(org.id) as session:
            last = await session.scalar(select(m.AuditEvent).order_by(m.AuditEvent.seq.desc()).limit(1))
        if last:
            body = {"organization": org.slug, "seq": last.seq, "hash": last.hash, "at": datetime.now(UTC).isoformat()}
            lines.append({**body, "signature": base64.b64encode(key.sign(canonical(body))).decode()})
    with _file().open("a", encoding="utf-8") as file:
        for line in lines:
            file.write(json.dumps(line) + "\n")
            # Also in the log, so that a log archive nobody can edit holds a second copy.
            log.info("audit_anchor", **line)
    return {"anchored": {line["organization"]: line["seq"] for line in lines}}


async def verify_anchors() -> dict[str, Any]:
    public, path, compared = _key().public_key(), _file(), 0
    orgs = {o.slug: o.id for o in await _organizations()}
    for slug, org in orgs.items():
        async with tenant_session(org) as session:
            broken = await session.scalar(text("SELECT first_broken FROM audit.verify()"))
        if broken is not None:
            raise Problem(f"audit chain of {slug} is broken at record {broken}")
    anchors = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line] if path.exists() else []
    for item in anchors:
        body = {k: v for k, v in item.items() if k != "signature"}
        try:
            public.verify(base64.b64decode(item["signature"]), canonical(body))
        except InvalidSignature:
            raise Problem(f"an anchor of {body.get('organization')} was changed") from None
        if body["organization"] not in orgs:
            raise Problem(f"organisation {body['organization']} is missing")
        async with tenant_session(orgs[body["organization"]]) as session:
            stored = await session.scalar(select(m.AuditEvent.hash).where(m.AuditEvent.seq == body["seq"]))
        if stored != body["hash"]:
            raise Problem(f"audit record {body['seq']} of {body['organization']} is {'missing' if stored is None else 'not the one that was anchored'}")
        compared += 1
    return {"anchors_compared": compared, "intact": True}


JOBS = {"directory": directory, "retention": retention, "anchor": anchor, "verify-anchors": verify_anchors}


async def main(name: str) -> int:
    configure(settings())
    try:
        log.info("maintenance_done", job=name, **await JOBS[name]())
        return 0
    except (Problem, httpx.HTTPError) as exc:
        log.error("maintenance_failed", job=name, error=str(exc) or type(exc).__name__)
        return 1
    finally:
        await engine().dispose()


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in JOBS:
        sys.exit(__doc__)
    sys.exit(asyncio.run(main(sys.argv[1])))
