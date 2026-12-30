"""Prepare the database: tables, permissions, checkpoints, knowledge and sample organisations.

Runs as the table owner, once per start. Running it again changes nothing that is already in place.
"""

import asyncio
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from sqlalchemy import delete, select

from iam_architect.core.config import settings
from iam_architect.db import models as m
from iam_architect.db.session import system_session, tenant_session
from iam_architect.knowledge.embedding import embed

AGENTS = [
    ("replenishment", "Avery Chen, regional inventory lead", "Reads stock for its stores and proposes orders. Used by the lab demonstration.",
     [{"resource": "inventory", "actions": ["inventory.read"], "stores": ["0412", "0413"]}], 90),
    ("support-assistant", "Sam Ortiz, customer service lead", "Answers order questions for the signed-in customer.",
     [{"resource": "order", "actions": ["order.read"], "stores": ["0412"]}], 60),
    ("price-watch", "Riley Novak, pricing analyst", "Compares shelf prices with the catalogue and reports differences.",
     [{"resource": "price", "actions": ["price.read"], "stores": ["0412", "0413", "0977"]}], 9),
]


def checkpoints() -> None:
    assert settings().checkpoint_url  # noqa: S101
    with psycopg.connect(settings().checkpoint_url.get_secret_value(), autocommit=True, row_factory=dict_row) as connection:  # type: ignore[union-attr]
        PostgresSaver(connection).setup()  # type: ignore[arg-type]
        connection.execute("GRANT USAGE ON SCHEMA graph TO iam_worker")
        connection.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA graph TO iam_worker")


async def organizations() -> dict[str, uuid.UUID]:
    async with system_session() as session:
        known = {o.slug: o.id for o in await session.scalars(select(m.Organization))}
        for slug, name in settings().organizations.items():
            if slug not in known:
                row = m.Organization(slug=slug, name=name)
                session.add(row)
                await session.flush()
                known[slug] = row.id
        return known


async def agents(org: uuid.UUID) -> None:
    async with tenant_session(org) as session:
        system = await session.scalar(select(m.User).where(m.User.subject == "system:sample-data"))
        if system is None:
            system = m.User(organization_id=org, subject="system:sample-data", username="sample-data", display_name="Sample data")
            session.add(system)
            await session.flush()
        known = {a.name for a in await session.scalars(select(m.RegisteredAgent))}
        for name, owner, purpose, scopes, days in AGENTS:
            if name not in known:
                session.add(m.RegisteredAgent(organization_id=org, name=name, spiffe_id=f"spiffe://{settings().spiffe_trust_domain}/agent/{name}", owner=owner, purpose=purpose, scopes=scopes, status="active",
                                              credential_reference="SPIRE workload entry, 5 minute JWT-SVID", expires_at=datetime.now(UTC) + timedelta(days=days), proposer_id=system.id))


def sections(path: Path) -> tuple[dict[str, str], list[tuple[str, str]]]:
    _, head, body = path.read_text("utf-8").split("---\n", 2)
    meta = dict(line.split(": ", 1) for line in head.strip().splitlines())
    parts = re.split(r"^## (.+)$", body, flags=re.M)[1:]
    return meta, [(t.strip(), x.strip()) for t, x in zip(parts[::2], parts[1::2], strict=True)]


async def knowledge(folder: Path, orgs: dict[str, uuid.UUID]) -> int:
    changed = 0
    for path in sorted(folder.glob("*.md")):
        meta, parts = sections(path)
        # A private document of an organisation that is not registered here must not become a shared one.
        if meta.get("organization") and (meta["organization"] not in orgs or not settings().sample_data):
            continue
        async with system_session() as session:
            row = await session.scalar(select(m.KnowledgeDocument).where(m.KnowledgeDocument.source_id == meta["id"]))
            if row and row.version == meta["version"]:
                continue
            if row:
                await session.execute(delete(m.KnowledgeChunk).where(m.KnowledgeChunk.document_id == row.id))
                await session.delete(row)
                await session.flush()
            org = orgs.get(meta.get("organization", ""))
            row = m.KnowledgeDocument(organization_id=org, source_id=meta["id"], title=meta["title"], version=meta["version"], url=meta.get("url", ""), synthetic=meta.get("synthetic") == "true")
            session.add(row)
            await session.flush()
            vectors = embed([f"{meta['title']}. {t}. {x}" for t, x in parts])
            session.add_all(m.KnowledgeChunk(organization_id=org, document_id=row.id, position=i, section=t, text=x, embedding=v) for i, ((t, x), v) in enumerate(zip(parts, vectors, strict=True)))
            changed += 1
    return changed


async def seed() -> None:
    orgs = await organizations()
    if settings().sample_data:
        await agents(orgs[settings().policy_owner])
    print(f"knowledge documents loaded: {await knowledge(Path('/app/knowledge'), orgs)}")


if __name__ == "__main__":
    command.upgrade(Config("/app/alembic.ini"), "head")
    checkpoints()
    asyncio.run(seed())
    print("database ready")
