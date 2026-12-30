"""Starts one locked-down container per job. It accepts only signed jobs that name a fixed template.
It never takes an image, a command or an option from a caller."""

import asyncio
import hashlib
import hmac
import json
import os
import uuid
from typing import Any, Literal

from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

if os.environ.get("SANDBOX_BACKEND") == "kubernetes":
    import kube as backend
else:
    import dockerd as backend  # type: ignore[no-redef]

KEY = os.environ["SANDBOX_KEY"].encode()
TIMEOUT = 110

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
one_at_a_time = asyncio.Semaphore(2)


class File(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(pattern=r"^[\w][\w./-]{0,120}$")
    content: str = Field(max_length=100_000)


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: Literal["policy", "evaluate", "python", "terraform"]
    files: list[File] = Field(min_length=1, max_length=40)


@app.post("/jobs")
async def run(request: Request, x_signature: str = Header()) -> dict[str, Any]:
    body = await request.body()
    if not hmac.compare_digest(hmac.new(KEY, body, hashlib.sha256).hexdigest(), x_signature):
        raise HTTPException(403, "invalid signature")
    try:
        job = Job.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(422, "invalid job") from exc
    async with one_at_a_time:
        try:
            out, error = await backend.execute(f"iam-sandbox-{uuid.uuid4().hex[:12]}", job.model_dump_json(), TIMEOUT)
        except TimeoutError:
            return {"template": job.template, "status": "failed", "output": "time limit reached"}
    try:
        return {"template": job.template, **json.loads(out.strip().splitlines()[-1])}
    except (ValueError, IndexError):
        return {"template": job.template, "status": "not completed", "output": error[-600:] or "the job gave no result"}


@app.get("/health")
async def health() -> dict[str, str]:
    if not await backend.healthy():
        raise HTTPException(503, "sandbox jobs cannot be started")
    return {"status": "ok"}
