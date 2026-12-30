"""Starts one locked-down container per job. This service can reach Docker, so it accepts only
signed jobs that name a fixed template. It never takes an image, a command or an option from a caller."""

import asyncio
import hashlib
import hmac
import json
import os
import uuid
from typing import Any, Literal

from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

KEY = os.environ["SANDBOX_KEY"].encode()
IMAGE = os.environ.get("SANDBOX_IMAGE", "iam-architect/sandbox-job")
LIMITS = [
    "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=65534:65534", "--memory=768m", "--memory-swap=768m",
    "--cpus=1.5", "--pids-limit=128", "--tmpfs=/work:rw,size=64m,mode=1777", "--tmpfs=/tmp:rw,size=16m,mode=1777", "--label=iam-architect.sandbox=job", "--log-driver=none",
]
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
    name = f"iam-sandbox-{uuid.uuid4().hex[:12]}"
    async with one_at_a_time:
        process = await asyncio.create_subprocess_exec(
            "docker", "run", "--rm", "--interactive", f"--name={name}", *LIMITS, IMAGE,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, error = await asyncio.wait_for(process.communicate(job.model_dump_json().encode()), TIMEOUT)
        except TimeoutError:
            await (await asyncio.create_subprocess_exec("docker", "kill", name, stdout=asyncio.subprocess.DEVNULL)).wait()
            return {"template": job.template, "status": "failed", "output": "time limit reached"}
    try:
        return {"template": job.template, **json.loads(out.decode().strip().splitlines()[-1])}
    except (ValueError, IndexError):
        return {"template": job.template, "status": "not completed", "output": error.decode(errors="replace")[-600:] or "the job gave no result"}


@app.get("/health")
async def health() -> dict[str, str]:
    process = await asyncio.create_subprocess_exec("docker", "image", "inspect", IMAGE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    if await process.wait():
        raise HTTPException(503, "sandbox image is missing")
    return {"status": "ok"}
