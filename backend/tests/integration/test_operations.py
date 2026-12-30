"""Regular jobs on the real database and directory: retention, owners who left, and audit anchors."""

import json
import uuid

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from iam_architect import maintenance
from iam_architect.core.config import settings
from iam_architect.db import session
from tests.integration.test_isolation import orgs


@pytest.fixture
async def jobs(monkeypatch, databases, tmp_path):
    """The jobs with their own database login, as in production."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    monkeypatch.setattr(session, "_engine", databases["MAINTENANCE_"])
    monkeypatch.setattr(session, "_factory", async_sessionmaker(databases["MAINTENANCE_"], expire_on_commit=False))
    key = tmp_path / "private.pem"
    key.write_bytes(Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    monkeypatch.setattr(settings(), "anchor_key_file", str(key))
    monkeypatch.setattr(settings(), "anchor_dir", str(tmp_path))
    return tmp_path


async def as_org(engine, org, statement, **values):
    async with engine.begin() as c:
        await c.execute(text("SELECT set_config('app.organization_id', :o, true)"), {"o": org})
        return (await c.execute(text(statement), values)).scalar()


def new_agent(maya, account):
    body = {"name": f"test-{uuid.uuid4().hex[:8]}", "owner": "Test owner", "owner_account": account, "purpose": "Exists only for this test run.",
            "scopes": [{"resource": "inventory", "actions": ["inventory.read"], "stores": ["0412"]}], "days_valid": 1}
    return maya.post("/agents/registry", body).raise_for_status().json()["id"], body["name"]


async def test_an_agent_stops_when_its_owner_has_no_account(jobs, maya, daniel, omar):
    kept, kept_name = new_agent(maya, "omar")
    lost, lost_name = new_agent(maya, f"left-{uuid.uuid4().hex[:6]}")
    for agent in (kept, lost):
        daniel.post(f"/agents/registry/{agent}/approve").raise_for_status()
    result = await maintenance.directory()
    assert lost_name in result["suspended"] and kept_name not in result["suspended"]
    state = {a["id"]: a["status"] for a in maya.get("/agents/registry")}
    assert (state[kept], state[lost]) == ("active", "suspended")

    # A new owner is not enough. A reviewer has to approve the agent again.
    assert daniel.post(f"/agents/registry/{lost}/owner", {"owner": "Omar Haddad", "owner_account": "omar"}).status_code == 403
    assert maya.post(f"/agents/registry/{kept}/owner", {"owner": "Omar Haddad", "owner_account": "omar"}).status_code == 409
    assert maya.post(f"/agents/registry/{lost}/owner", {"owner": "Omar Haddad", "owner_account": "omar"}).json()["status"] == "requested"
    assert daniel.post(f"/agents/registry/{lost}/approve").json()["status"] == "active"
    assert lost_name not in (await maintenance.directory())["suspended"]
    for agent in (kept, lost):
        omar.post(f"/agents/registry/{agent}/revoke").raise_for_status()


async def test_a_directory_that_does_not_answer_suspends_nobody(jobs, monkeypatch, maya, daniel, omar):
    agent, _ = new_agent(maya, f"left-{uuid.uuid4().hex[:6]}")
    daniel.post(f"/agents/registry/{agent}/approve").raise_for_status()
    monkeypatch.setattr(settings(), "directory_url", "http://keycloak:8080/realms/does-not-exist")
    assert await maintenance.main("directory") == 1
    assert next(a for a in maya.get("/agents/registry") if a["id"] == agent)["status"] == "active"
    omar.post(f"/agents/registry/{agent}/revoke").raise_for_status()


async def test_maintenance_cannot_bring_an_agent_back(databases):
    org = (await orgs(databases["MAINTENANCE_"]))["northstar"]
    with pytest.raises(DBAPIError, match="row-level security"):
        await as_org(databases["MAINTENANCE_"], org, "UPDATE app.registered_agents SET status = 'revoked' WHERE status = 'active'")


async def test_a_purged_request_is_gone_and_its_hashes_stay(databases, jobs, maya, daniel, ines):
    request = maya.submit("Design an authorization framework for returns APIs using RBAC, ABAC, least privilege and separation of duties.")
    maya.wait(request, "awaiting_approval")
    org, engine = (await orgs(databases["MAINTENANCE_"]))["northstar"], databases["MAINTENANCE_"]
    with pytest.raises(DBAPIError, match="still open"):
        await as_org(engine, org, "SELECT app.purge_request(CAST(:i AS uuid))", i=request)
    sha = daniel.pending(request)["version"]["sha256"]
    daniel.decide(request, "reject", "Test").raise_for_status()
    maya.wait(request, "rejected")
    other = (await orgs(engine))["contoso"]
    with pytest.raises(DBAPIError, match="not found"):
        await as_org(engine, other, "SELECT app.purge_request(CAST(:i AS uuid))", i=request)

    evidence = await as_org(engine, org, "SELECT app.purge_request(CAST(:i AS uuid))", i=request)
    assert {"kind", "sha256", "decision"} <= set(evidence[0]) and any(e["sha256"] == sha and e["decision"] == "rejected" for e in evidence)
    assert maya.call("GET", f"/architecture/requests/{request}").status_code == 404
    async with databases["WORKER_"].begin() as c:
        assert await c.scalar(text("SELECT count(*) FROM graph.checkpoints WHERE thread_id = :i"), {"i": request}) == 0
    assert ines.get("/audit/verify")["intact"], "removing a request must not touch the audit trail"


async def test_retention_is_off_by_default(jobs):
    assert (await maintenance.retention())["removed"] == 0


async def test_anchors_reveal_what_the_database_cannot(databases, jobs, maya, monkeypatch):
    maya.post("/agents/registry/00000000-0000-0000-0000-000000000000/approve")
    assert (await maintenance.anchor())["anchored"]["northstar"] > 0
    assert (await maintenance.verify_anchors())["intact"]
    file = jobs / "anchors.jsonl"
    original = file.read_text()
    line = json.loads(original.splitlines()[-1])

    # Someone edits the anchor file.
    file.write_text(json.dumps(line | {"seq": line["seq"] - 1}) + "\n")
    with pytest.raises(maintenance.Problem, match="was changed"):
        await maintenance.verify_anchors()

    # The newest records were cut off: the chain alone still looks intact, the signed anchor does not match.
    import base64

    from iam_architect.core.hashing import canonical
    body = {k: v for k, v in line.items() if k != "signature"} | {"seq": line["seq"] + 100_000}
    file.write_text(json.dumps(body | {"signature": base64.b64encode(maintenance._key().sign(canonical(body))).decode()}) + "\n")
    with pytest.raises(maintenance.Problem, match="missing"):
        await maintenance.verify_anchors()
    file.write_text(original)
    assert (await maintenance.verify_anchors())["intact"]
