"""Redis: live progress, the wake-up queue and rate limits. PostgreSQL stays the source of truth."""

import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

import redis.asyncio as redis
import structlog

from iam_architect.core.config import settings

log = structlog.get_logger()
QUEUE = "jobs"
_client: redis.Redis | None = None


def client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(settings().redis_url.get_secret_value(), decode_responses=True)
    return _client


async def publish(request_id: uuid.UUID, kind: str, **data: Any) -> None:
    """Best effort: a missed event delays the screen, not the work."""
    try:
        await client().publish(f"events:{request_id}", json.dumps({"kind": kind, **data}))
    except redis.RedisError as exc:
        log.warning("event_not_published", error=type(exc).__name__)


async def subscribe(request_id: uuid.UUID) -> AsyncIterator[str | None]:
    """Yields messages, and None every few seconds so the caller can notice a closed connection."""
    async with client().pubsub() as channel:
        await channel.subscribe(f"events:{request_id}")
        while True:
            message = await channel.get_message(ignore_subscribe_messages=True, timeout=5)
            yield message["data"] if message else None


async def wake_worker(organization_id: uuid.UUID, request_id: uuid.UUID) -> None:
    """The worker also polls the database, so losing this message only adds a short delay."""
    try:
        await client().lpush(QUEUE, json.dumps([str(organization_id), str(request_id)]))
    except redis.RedisError as exc:
        log.warning("worker_not_woken", error=type(exc).__name__)


async def within_limit(key: str, limit: int, seconds: int) -> bool:
    async with client().pipeline(transaction=True) as pipe:
        await pipe.incr(f"limit:{key}")
        await pipe.expire(f"limit:{key}", seconds, nx=True)
        count, _ = await pipe.execute()
    return count <= limit


async def healthy() -> bool:
    try:
        return bool(await client().ping())
    except redis.RedisError:
        return False
