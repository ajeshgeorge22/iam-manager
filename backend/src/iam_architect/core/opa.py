"""Client for Open Policy Agent. Any problem at all is a denial."""

from dataclasses import dataclass, field
from typing import Any

import httpx
import structlog

from iam_architect.core import tls
from iam_architect.core.config import settings
from iam_architect.core.telemetry import DECISIONS, OPA_SECONDS

log = structlog.get_logger()


@dataclass(frozen=True)
class Decision:
    allow: bool
    reasons: list[str] = field(default_factory=list)
    available: bool = True


_client: httpx.AsyncClient | None = None


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(base_url=settings().opa_url, timeout=2.0, verify=tls.context())
    return _client


async def decide(path: str, document: dict[str, Any]) -> Decision:
    try:
        with OPA_SECONDS.time():
            response = await client().post(f"/v1/data/{path}", json={"input": document})
        response.raise_for_status()
        result = response.json()["result"]
        if type(result["allow"]) is not bool or not isinstance(result["reasons"], list):
            raise ValueError("unexpected decision format")
        decision = Decision(result["allow"], [str(r) for r in result["reasons"]])
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        log.error("opa_unavailable", path=path, error=type(exc).__name__)
        decision = Decision(False, ["authorization service unavailable"], available=False)
    DECISIONS.labels(str(document.get("action", path)), "allow" if decision.allow else "deny").inc()
    return decision


async def query(path: str, document: dict[str, Any] | None = None) -> Any:
    """Read a policy document. Raises when OPA cannot answer, so callers cannot mistake silence for success."""
    response = await client().post(f"/v1/data/{path}", json={"input": document or {}})
    response.raise_for_status()
    body = response.json()
    if "result" not in body:
        raise LookupError(f"OPA has no document at {path}")
    return body["result"]


async def healthy() -> bool:
    try:
        return (await client().get("/health", params={"bundles": "true"})).status_code == 200
    except httpx.HTTPError:
        return False
