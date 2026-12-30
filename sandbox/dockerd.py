"""Runs a sandbox job as a container on this machine. For the local setup only: it needs the Docker socket."""

import asyncio
import os

IMAGE = os.environ.get("SANDBOX_IMAGE", "iam-architect/sandbox-job")
LIMITS = [
    "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=65534:65534", "--memory=768m", "--memory-swap=768m",
    "--cpus=1.5", "--pids-limit=128", "--tmpfs=/work:rw,size=64m,mode=1777", "--tmpfs=/tmp:rw,size=16m,mode=1777", "--label=iam-architect.sandbox=job", "--log-driver=none",
]


async def execute(name: str, job: str, seconds: int) -> tuple[str, str]:
    process = await asyncio.create_subprocess_exec(
        "docker", "run", "--rm", "--interactive", f"--name={name}", *LIMITS, IMAGE,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, error = await asyncio.wait_for(process.communicate(job.encode()), seconds)
    except TimeoutError:
        await (await asyncio.create_subprocess_exec("docker", "kill", name, stdout=asyncio.subprocess.DEVNULL)).wait()
        raise
    return out.decode(), error.decode(errors="replace")


async def healthy() -> bool:
    process = await asyncio.create_subprocess_exec("docker", "image", "inspect", IMAGE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    return not await process.wait()
