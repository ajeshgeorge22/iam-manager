import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from iam_architect.core.config import settings

_engine: AsyncEngine | None = None
_factory: async_sessionmaker[AsyncSession] | None = None


def engine() -> AsyncEngine:
    global _engine, _factory
    if _engine is None:
        _engine = create_async_engine(settings().database_url.get_secret_value(), pool_size=8, pool_pre_ping=True)
        _factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


@asynccontextmanager
async def tenant_session(organization_id: uuid.UUID) -> AsyncIterator[AsyncSession]:
    """A transaction that can only see one organisation.

    The setting lasts for this transaction only, so a pooled connection cannot carry it to
    the next caller. Without it, row-level security makes every tenant query fail.
    """
    engine()
    assert _factory is not None  # noqa: S101
    async with _factory() as session, session.begin():
        await session.execute(
            text("SELECT set_config('app.organization_id', :org, true)"), {"org": str(organization_id)}
        )
        yield session


@asynccontextmanager
async def system_session() -> AsyncIterator[AsyncSession]:
    """For the few tables without tenant data, such as looking up an organisation by name."""
    engine()
    assert _factory is not None  # noqa: S101
    async with _factory() as session, session.begin():
        yield session
