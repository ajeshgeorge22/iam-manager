"""Client for the sandbox runner. A job that cannot run is reported as not completed, never as passed."""

import json
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from iam_architect.core import tls
from iam_architect.core.config import settings
from iam_architect.core.hashing import sign


class JobResult(BaseModel):
    template: str
    status: Literal["passed", "failed", "not completed"]
    passed: int = 0
    failed: int = 0
    details: list[dict[str, Any]] = []
    output: str = ""


async def run(template: str, files: list[dict[str, str]]) -> JobResult:
    key = settings().sandbox_key
    if key is None:
        return JobResult(template=template, status="not completed", output="sandbox is not configured")
    body = json.dumps({"template": template, "files": files}).encode()
    headers = {"X-Signature": sign(key.get_secret_value(), body), "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(base_url=settings().sandbox_url, timeout=150, verify=tls.context()) as client:
            response = await client.post("/jobs", content=body, headers=headers)
            response.raise_for_status()
            return JobResult.model_validate(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        return JobResult(template=template, status="not completed", output=f"sandbox unavailable: {type(exc).__name__}")
