"""Runs workflows. Wakes on a Redis message and also polls the database, so no run is lost."""

import asyncio
import json
import os
import signal
import uuid
from pathlib import Path
from typing import Any

os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

import redis.asyncio as redis
import structlog
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command
from prometheus_client import start_http_server
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import text, update

from iam_architect.core import events
from iam_architect.core.config import settings
from iam_architect.core.telemetry import ACTIVE, configure, tracer
from iam_architect.db.models import ArchitectureRequest
from iam_architect.db.session import engine, system_session, tenant_session
from iam_architect.graph import store
from iam_architect.graph.build import build_graph
from iam_architect.graph.llm_step import BudgetReached, Cancelled
from iam_architect.graph.nodes import stop
from iam_architect.graph.state import GRAPH_VERSION
from iam_architect.llm.base import get_client

log = structlog.get_logger()
POLL_SECONDS = 10
HEARTBEAT = Path("/tmp/heartbeat")  # noqa: S108
PARALLEL_RUNS = 2


class Worker:
    def __init__(self, graph: Any) -> None:
        self.graph = graph
        self.active: dict[uuid.UUID, asyncio.Task[None]] = {}
        self.slots = asyncio.Semaphore(PARALLEL_RUNS)
        self.stopping = asyncio.Event()

    async def run_forever(self) -> None:
        listener = asyncio.create_task(self.listen())
        while not self.stopping.is_set():
            try:
                async with system_session() as session:
                    for org, request_id in await session.execute(text("SELECT * FROM app.pending_jobs()")):
                        self.start(org, request_id)
                # Written only after the database answered. A worker that hangs stops writing and is restarted.
                HEARTBEAT.touch()
            except Exception as exc:
                log.error("poll_failed", error=str(exc)[:300])
            try:
                await asyncio.wait_for(self.stopping.wait(), POLL_SECONDS)
            except TimeoutError:
                continue
        listener.cancel()
        # Unfinished runs keep their last checkpoint. Another worker continues them.
        running = list(self.active.values())
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)

    async def listen(self) -> None:
        while True:
            try:
                item = await events.client().brpop([events.QUEUE], timeout=3)
                if item:
                    org, request_id = json.loads(item[1])
                    self.start(uuid.UUID(org), uuid.UUID(request_id))
            except (redis.RedisError, ValueError) as exc:
                log.warning("queue_unavailable", error=type(exc).__name__)
                await asyncio.sleep(3)

    def start(self, org: uuid.UUID, request_id: uuid.UUID) -> None:
        if request_id not in self.active:
            task = asyncio.create_task(self.process(org, request_id))
            self.active[request_id] = task
            task.add_done_callback(lambda _: self.active.pop(request_id, None))

    async def process(self, org: uuid.UUID, request_id: uuid.UUID) -> None:
        # The lock belongs to this connection, so it disappears by itself if the worker dies.
        async with self.slots, engine().connect() as lock:
            key = int.from_bytes(request_id.bytes[-8:], "big", signed=True)
            if not await lock.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": key}):
                return
            try:
                with tracer.start_as_current_span("workflow", attributes={"iam.request_id": str(request_id)}):
                    with ACTIVE.track_inprogress():
                        await self.advance(org, request_id)
            finally:
                await lock.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})

    async def advance(self, org: uuid.UUID, request_id: uuid.UUID) -> None:
        async with tenant_session(org) as session:
            row = await session.get(ArchitectureRequest, request_id)
        if row is None or row.status not in ("queued", "running"):
            return
        if row.graph_version != GRAPH_VERSION:
            await stop(org, request_id, "this run was started by an incompatible version")
            return
        config = {"configurable": {"thread_id": str(request_id)}, "recursion_limit": 120}
        try:
            snapshot = await self.graph.aget_state(config)
            waiting = any(task.interrupts for task in snapshot.tasks)
            if not snapshot.values:
                work: Any = {"request_id": str(request_id), "organization_id": str(org), "user_id": str(row.requester_id), "graph_version": GRAPH_VERSION}
            elif waiting and row.pending_resume:
                work = Command(resume=row.pending_resume)
            elif snapshot.next and not waiting:
                log.info("resuming_after_interruption", request_id=str(request_id), next=list(snapshot.next))
                await store.running_executions_interrupted(org, request_id)
                work = None
            else:
                return
            async with asyncio.timeout(settings().run_time_limit_seconds):
                await self.graph.ainvoke(work, config, durability="sync")
            async with tenant_session(org) as session:
                await session.execute(update(ArchitectureRequest).where(ArchitectureRequest.id == request_id).values(pending_resume=None))
        except Cancelled:
            log.info("cancelled", request_id=str(request_id))
        except BudgetReached as exc:
            await stop(org, request_id, str(exc))
        except TimeoutError:
            await stop(org, request_id, "time limit reached")
        except Exception as exc:
            log.exception("workflow_failed", request_id=str(request_id))
            await stop(org, request_id, f"unexpected error: {type(exc).__name__}")


async def main() -> None:
    cfg = settings()
    configure(cfg)
    start_http_server(9000)
    assert cfg.checkpoint_url  # noqa: S101
    async with AsyncConnectionPool(
        cfg.checkpoint_url.get_secret_value(), min_size=1, max_size=6, open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    ) as pool:
        worker = Worker(build_graph(get_client(), AsyncPostgresSaver(pool)))  # type: ignore[arg-type]
        for sig in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_running_loop().add_signal_handler(sig, worker.stopping.set)
        log.info("worker_ready", llm=cfg.llm_provider)
        await worker.run_forever()


if __name__ == "__main__":
    asyncio.run(main())
