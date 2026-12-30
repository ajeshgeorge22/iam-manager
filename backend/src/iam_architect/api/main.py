import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from iam_architect.api import approvals, platform, problems, requests
from iam_architect.core import events, opa
from iam_architect.core.config import settings
from iam_architect.core.telemetry import HTTP_SECONDS, configure, tracer
from iam_architect.db.session import engine, system_session

MAX_BODY = 1_000_000


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure(settings())
    yield
    await engine().dispose()


app = FastAPI(
    title="IAM Architect AI", version="0.1.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None,
    description="Agents propose, deterministic tools verify, people approve, identity platforms enforce. Synthetic data only.",
)
problems.install(app)
for module in (requests, approvals, platform):
    app.include_router(module.router, prefix="/api/v1")


@app.middleware("http")
async def observe(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    structlog.contextvars.clear_contextvars()
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        return Response(status_code=413)
    started = time.perf_counter()
    with tracer.start_as_current_span(f"{request.method} {request.url.path}"):
        response = await call_next(request)
    route = getattr(request.scope.get("route"), "path", "unmatched")
    HTTP_SECONDS.labels(request.method, route, response.status_code).observe(time.perf_counter() - started)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/health", tags=["Health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready", tags=["Health"])
async def ready(response: Response) -> dict[str, bool]:
    async def database() -> bool:
        try:
            async with system_session() as session:
                return bool(await session.scalar(text("SELECT 1")))
        except Exception:
            return False

    state = {"database": await database(), "opa": await opa.healthy(), "redis": await events.healthy()}
    response.status_code = 200 if all(state.values()) else 503
    return state


@app.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
