"""Runs a sandbox job as a pod in a namespace of its own. The service account may only create and delete pods and
config maps there. The pod is fixed below; nothing from a caller reaches it except the job's files."""

import asyncio
import json
import os
import ssl
import time
from calendar import timegm
from pathlib import Path
from typing import Any

import httpx

ACCOUNT = Path("/var/run/secrets/kubernetes.io/serviceaccount")
NAMESPACE = os.environ.get("SANDBOX_NAMESPACE", "iam-sandbox")
IMAGE = os.environ.get("SANDBOX_IMAGE", "")
RUNTIME = os.environ.get("SANDBOX_RUNTIME_CLASS", "")
NODE_SELECTOR = json.loads(os.environ.get("SANDBOX_NODE_SELECTOR") or "{}")
PULL_SECRET = os.environ.get("SANDBOX_PULL_SECRET", "")
LABEL = {"app.kubernetes.io/name": "sandbox-job"}
# A config map holds at most 1 MiB. The largest real job is a few tens of kilobytes.
MAX_INPUT = 900_000
STALE_SECONDS = 600


def api() -> httpx.AsyncClient:
    address = f"https://{os.environ['KUBERNETES_SERVICE_HOST']}:{os.environ['KUBERNETES_SERVICE_PORT']}"
    trust = ssl.create_default_context(cafile=str(ACCOUNT / "ca.crt"))
    # The token is short-lived and replaced on disk, so it is read for every job.
    return httpx.AsyncClient(base_url=f"{address}/api/v1/namespaces/{NAMESPACE}", verify=trust, timeout=15,
                             headers={"Authorization": f"Bearer {(ACCOUNT / 'token').read_text().strip()}"})


def pod(name: str, seconds: int) -> dict[str, Any]:
    limits = {"cpu": "1500m", "memory": "768Mi", "ephemeral-storage": "128Mi"}
    spec: dict[str, Any] = {
        "restartPolicy": "Never", "activeDeadlineSeconds": seconds, "automountServiceAccountToken": False, "enableServiceLinks": False, "terminationGracePeriodSeconds": 0,
        "securityContext": {"runAsNonRoot": True, "runAsUser": 65534, "runAsGroup": 65534, "fsGroup": 65534, "seccompProfile": {"type": "RuntimeDefault"}},
        "containers": [{
            "name": "job", "image": IMAGE, "imagePullPolicy": "IfNotPresent", "command": ["sh", "-c", "exec python -I /opt/run.py < /input/job.json"],
            "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True, "capabilities": {"drop": ["ALL"]}},
            "resources": {"requests": {"cpu": "250m", "memory": "256Mi", "ephemeral-storage": "64Mi"}, "limits": limits},
            "volumeMounts": [{"name": "input", "mountPath": "/input", "readOnly": True}, {"name": "work", "mountPath": "/work"}, {"name": "tmp", "mountPath": "/tmp"}],
        }],
        "volumes": [{"name": "input", "configMap": {"name": name}}, {"name": "work", "emptyDir": {"sizeLimit": "64Mi"}}, {"name": "tmp", "emptyDir": {"sizeLimit": "16Mi"}}],
    }
    if RUNTIME:
        spec["runtimeClassName"] = RUNTIME
    if NODE_SELECTOR:
        spec["nodeSelector"] = NODE_SELECTOR
    if PULL_SECRET:
        spec["imagePullSecrets"] = [{"name": PULL_SECRET}]
    return {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": name, "labels": LABEL}, "spec": spec}


async def execute(name: str, job: str, seconds: int) -> tuple[str, str]:
    """Returns the output and an explanation if there is none. Raises TimeoutError when the time limit is reached."""
    if len(job.encode()) > MAX_INPUT:
        return "", "the job's files are too large"
    async with api() as http:
        await sweep(http)
        try:
            (await http.post("/configmaps", json={"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": name, "labels": LABEL}, "data": {"job.json": job}})).raise_for_status()
            (await http.post("/pods", json=pod(name, seconds))).raise_for_status()
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                reply = await http.get(f"/pods/{name}")
                reply.raise_for_status()
                status = reply.json()["status"]
                if status.get("reason") == "DeadlineExceeded":
                    raise TimeoutError
                if status.get("phase") in ("Succeeded", "Failed"):
                    # Only output of a job that ended normally counts.
                    if status["phase"] == "Failed":
                        return "", f"the job stopped early: {status.get('reason') or 'error'}"
                    return (await http.get(f"/pods/{name}/log", params={"container": "job"})).raise_for_status().text, ""
                await asyncio.sleep(0.4)
            raise TimeoutError
        except httpx.HTTPStatusError as exc:
            return "", f"the cluster refused the job ({exc.response.status_code})"
        except httpx.HTTPError as exc:
            return "", f"the cluster could not be reached ({type(exc).__name__})"
        finally:
            for kind in ("pods", "configmaps"):
                try:
                    await http.request("DELETE", f"/{kind}/{name}", params={"gracePeriodSeconds": 0})
                except httpx.HTTPError as exc:
                    print(json.dumps({"event": "job_not_removed", "job": name, "kind": kind, "error": type(exc).__name__}), flush=True)


async def sweep(http: httpx.AsyncClient) -> None:
    """Remove what an earlier runner left behind when it was stopped in the middle of a job."""
    for kind in ("pods", "configmaps"):
        reply = await http.get(f"/{kind}", params={"labelSelector": "app.kubernetes.io/name=sandbox-job"})
        for item in reply.json().get("items", []) if reply.status_code == 200 else []:
            created = timegm(time.strptime(item["metadata"]["creationTimestamp"], "%Y-%m-%dT%H:%M:%SZ"))
            if time.time() - created > STALE_SECONDS:
                await http.request("DELETE", f"/{kind}/{item['metadata']['name']}", params={"gracePeriodSeconds": 0})


async def healthy() -> bool:
    try:
        async with api() as http:
            return bool(IMAGE) and (await http.get("/pods", params={"limit": 1})).status_code == 200
    except (httpx.HTTPError, OSError, KeyError):
        return False
