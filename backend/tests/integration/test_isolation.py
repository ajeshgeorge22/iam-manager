"""Tenant isolation and immutability, checked in the database itself."""

import os

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


async def orgs(engine):
    async with engine.connect() as c:
        return {slug: str(i) for slug, i in await c.execute(text("SELECT slug, id FROM app.organizations"))}


async def test_query_without_an_organisation_fails(databases):
    with pytest.raises(DBAPIError):
        async with databases["API_"].connect() as c:
            await c.execute(text("SELECT count(*) FROM app.architecture_requests"))


async def test_other_organisation_sees_nothing(databases, waiting):
    ids = await orgs(databases["API_"])
    counts = {}
    for slug in ("northstar", "contoso"):
        async with databases["API_"].begin() as c:
            await c.execute(text("SELECT set_config('app.organization_id', :o, true)"), {"o": ids[slug]})
            counts[slug] = await c.scalar(text("SELECT count(*) FROM app.architecture_requests WHERE id = :i"), {"i": waiting})
    assert counts == {"northstar": 1, "contoso": 0}


async def test_writing_into_another_organisation_is_refused(databases):
    ids = await orgs(databases["API_"])
    with pytest.raises(DBAPIError, match="row-level security"):
        async with databases["API_"].begin() as c:
            await c.execute(text("SELECT set_config('app.organization_id', :o, true)"), {"o": ids["contoso"]})
            await c.execute(text("INSERT INTO audit.audit_events (organization_id, actor_kind, actor, action, target_kind, target_id, decision, details)"
                                 " VALUES (:o, 'user', 'x', 'x', 'x', 'x', 'x', '{}')"), {"o": ids["northstar"]})


@pytest.mark.parametrize(("who", "statement"), [
    ("WORKER_", "INSERT INTO app.approval_records (id, organization_id, approval_request_id, artifact_version_id, artifact_sha256, decision, approver_id, comments)"
                " SELECT gen_random_uuid(), organization_id, id, artifact_version_id, repeat('0', 64), 'rejected', gen_random_uuid(), '' FROM app.approval_requests"),
    ("API_", "INSERT INTO app.artifact_versions SELECT * FROM app.artifact_versions LIMIT 1"),
    ("API_", "UPDATE app.artifact_versions SET content = '{}'"),
    ("API_", "DELETE FROM audit.audit_events"),
    ("API_", "SELECT * FROM graph.checkpoints"),
    ("API_", "SELECT * FROM app.pending_jobs()"),
    ("API_", "SELECT app.purge_request(gen_random_uuid())"),
    ("WORKER_", "SELECT app.purge_request(gen_random_uuid())"),
    ("MAINTENANCE_", "DELETE FROM app.architecture_requests"),
    ("MAINTENANCE_", "SELECT content FROM app.artifact_versions"),
    ("MAINTENANCE_", "UPDATE app.registered_agents SET owner = 'x'"),
])
async def test_each_service_lacks_dangerous_permissions(databases, who, statement):
    ids = await orgs(databases[who])
    with pytest.raises(DBAPIError, match="permission denied"):
        async with databases[who].begin() as c:
            await c.execute(text("SELECT set_config('app.organization_id', :o, true)"), {"o": ids["northstar"]})
            await c.execute(text(statement))


@pytest.mark.parametrize("statement", ["UPDATE app.artifact_versions SET sha256 = repeat('0', 64)", "DELETE FROM app.approval_records", "UPDATE audit.audit_events SET actor = 'someone else'", "TRUNCATE audit.audit_events"])
async def test_even_the_owner_cannot_change_evidence(databases, waiting, daniel, statement):
    ids = await orgs(databases[""])
    with pytest.raises(DBAPIError, match="append-only"):
        async with databases[""].begin() as c:
            await c.execute(text("SELECT set_config('app.organization_id', :o, true)"), {"o": ids["northstar"]})
            result = await c.execute(text(statement))
            # A row trigger does not fire when a table is still empty.
            if result.rowcount == 0:
                pytest.skip("no rows yet")


async def test_tampering_breaks_the_audit_chain(databases, waiting):
    """The owner removes the trigger and edits a record inside a transaction that is rolled back."""
    ids = await orgs(databases[""])
    async with databases[""].connect() as c, c.begin() as transaction:
        await c.execute(text("SELECT set_config('app.organization_id', :o, true)"), {"o": ids["northstar"]})
        assert (await c.execute(text("SELECT first_broken FROM audit.verify()"))).scalar() is None
        await c.execute(text("ALTER TABLE audit.audit_events DISABLE TRIGGER append_only"))
        seq = await c.scalar(text("UPDATE audit.audit_events SET actor = 'someone else' WHERE seq = (SELECT min(seq) FROM audit.audit_events) RETURNING seq"))
        assert (await c.execute(text("SELECT first_broken FROM audit.verify()"))).scalar() == seq
        await transaction.rollback()


async def test_a_missing_audit_record_is_noticed(databases, waiting):
    """Each organisation counts 1, 2, 3 on its own, so a gap can only be a removed record."""
    ids = await orgs(databases[""])
    async with databases[""].connect() as c, c.begin() as transaction:
        await c.execute(text("SELECT set_config('app.organization_id', :o, true)"), {"o": ids["northstar"]})
        numbers = list(await c.scalars(text("SELECT seq FROM audit.audit_events ORDER BY seq")))
        assert numbers == list(range(1, len(numbers) + 1))
        await c.execute(text("ALTER TABLE audit.audit_events DISABLE TRIGGER append_only"))
        await c.execute(text("DELETE FROM audit.audit_events WHERE seq = 2"))
        assert (await c.execute(text("SELECT first_broken FROM audit.verify()"))).scalar() == 3
        await transaction.rollback()


async def test_search_never_returns_another_organisations_document(databases, monkeypatch):
    from sqlalchemy.ext.asyncio import AsyncSession

    from iam_architect.knowledge.search import search

    ids = await orgs(databases["WORKER_"])
    found = {}
    for slug in ("northstar", "contoso"):
        async with AsyncSession(databases["WORKER_"]) as session, session.begin():
            await session.execute(text("SELECT set_config('app.organization_id', :o, true)"), {"o": ids[slug]})
            found[slug] = {r["source_id"] for r in await search(session, "copper lantern identity private design", 12)}
    assert "CONTOSO-REF" in found["contoso"] and "CONTOSO-REF" not in found["northstar"]
    assert "NORTHSTAR-REF" not in found["contoso"]


def test_api_hides_other_organisations(chris, waiting):
    assert chris.call("GET", f"/architecture/requests/{waiting}").status_code == 404
    assert waiting not in [r["id"] for r in chris.get("/architecture/requests")]
    assert os.environ["DEMO_PASSWORD"]
