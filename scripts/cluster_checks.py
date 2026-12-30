"""Checks on the test cluster from scripts/cluster.py. It breaks things on purpose, so never use it on a real cluster.

  python scripts/cluster_checks.py               all groups
  python scripts/cluster_checks.py network       one group: state, network, sandbox, certificates, jobs, restore, failures
"""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cluster import AGENT, SERVER, VERSION, apply, docker, job, kubectl

failed = 0


def expect(name: str, good: bool, detail: object = "") -> None:
    global failed
    failed += not good
    print(f"{'pass' if good else 'FAIL'}  {name}{f': {detail}' if detail != '' else ''}", flush=True)
    if not good and os.environ.get("GITHUB_ACTIONS"):
        text = str(detail).replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print(f"::error title={name.replace(':', ' ').replace(',', ' ')}::{text or 'failed'}", flush=True)


def iam(*args: str, check: bool = True, text: str | None = None) -> str:
    return kubectl("-n", "iam", *args, check=check, text=text).strip()


def python(target: str, code: str) -> str:
    return iam("exec", "-i", f"deploy/{target}", "--", "python", "-", text=code, check=False)


def sql(statement: str, database: str = "iam", where: str = "deploy/postgres") -> str:
    return kubectl("-n", "iam-deps", "exec", "-i", where, "--", "psql", "-U", "postgres", "-d", database, "-qAt", "-v", "ON_ERROR_STOP=1", text=statement).strip()


def web(path: str = "/login") -> int:
    done = subprocess.run(["curl", "-sk", "-o", "-", "-w", "%{http_code}", "--max-time", "5", "--resolve", "iam.northstar.test:8443:127.0.0.1", f"https://iam.northstar.test:8443{path}"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return int(done.stdout[-3:] or 0)


def run_cron(name: str) -> tuple[bool, str]:
    """Start a scheduled job now. Returns whether it succeeded, and its last log line."""
    run = f"{name}-check-{int(time.time())}"
    iam("create", "job", run, f"--from=cronjob/{name}")
    for _ in range(90):
        status = json.loads(iam("get", "job", run, "-o", "json"))["status"]
        kinds = {c["type"] for c in status.get("conditions", []) if c["status"] == "True"}
        if kinds & {"Complete", "Failed"}:
            log = iam("logs", f"job/{run}", "--tail=3", check=False)
            iam("delete", "job", run)
            return "Complete" in kinds, log.splitlines()[-1] if log else ""
        time.sleep(1)
    return False, "no result"


def state() -> None:
    pods = json.loads(iam("get", "pods", "-o", "json"))["items"]
    serving = [p for p in pods if p["status"]["phase"] == "Running"]
    spread = {p["metadata"]["labels"]["app.kubernetes.io/name"]: set() for p in serving}
    for p in serving:
        spread[p["metadata"]["labels"]["app.kubernetes.io/name"]].add(p["spec"]["nodeName"])
    expect("Every service with two copies runs on two nodes", all(len(n) == 2 for s, n in spread.items() if s != "promoter"), {k: len(v) for k, v in spread.items()})
    expect("The namespace accepts only restricted pods", "restricted" in iam("get", "ns", "iam", "-o", "jsonpath={.metadata.labels}"))
    expect("The site answers over HTTPS", web() == 200)
    refused = docker("run", "--rm", "--read-only", "-e", "ENVIRONMENT=production", "-e", "DATABASE_URL=postgresql://x/y", "-e", "REDIS_URL=redis://x", f"iam-architect/backend:{VERSION}",
                     "python", "-c", "from iam_architect.core.config import settings\ntry: settings()\nexcept Exception as e: print('refused' if 'not safe for production' in str(e) else e)", quiet=True)
    expect("The image refuses to start with unsafe settings", "refused" in refused)
    plain = python("api", "import asyncio, os, psycopg\nurl = os.environ['DATABASE_URL'].replace('+psycopg', '').replace('verify-full', 'disable')\ntry: psycopg.connect(url, connect_timeout=5); print('connected')\nexcept psycopg.OperationalError as e: print('refused')")
    expect("The database refuses unencrypted connections", plain == "refused", plain)


def network() -> None:
    probe = ("import socket, sys\nfor name, port in {targets}:\n    try: socket.create_connection((name, port), 4).close(); print(name, 'open')\n    except OSError: print(name, 'closed')")

    def ask(source: str, *targets: tuple[str, int]) -> dict[str, str]:
        return dict(line.split() for line in python(source, probe.replace("{targets}", repr(list(targets)))).splitlines())

    seen = ask("worker", ("promoter", 8000), ("api", 8000), ("opa", 8181), ("sandbox-runner", 8000), ("1.1.1.1", 443), ("kubernetes.default.svc", 443))
    expect("The worker reaches only the policy engine and the sandbox", seen == {"promoter": "closed", "api": "closed", "opa": "open", "sandbox-runner": "open", "1.1.1.1": "closed", "kubernetes.default.svc": "closed"}, seen)
    seen = ask("sandbox-runner", ("postgres.iam-deps.svc", 5432), ("opa", 8181), ("1.1.1.1", 443), ("kubernetes.default.svc", 443))
    expect("The sandbox runner reaches only the cluster's API", list(seen.values()) == ["closed", "closed", "closed", "open"], seen)
    js = "for (const [h,p] of [['opa',8181],['promoter',8000],['sandbox-runner',8000],['api',8000]]) await new Promise(r => { const s=require('net').connect(p,h).setTimeout(4000); const end=(x)=>{console.log(h,x);s.destroy();r()}; s.on('connect',()=>end('open')).on('error',()=>end('closed')).on('timeout',()=>end('closed')) })"
    out = iam("exec", "deploy/web", "--", "node", "-e", f"(async()=>{{{js}}})()", check=False)
    expect("The web server reaches only the API", out.split() == ["opa", "closed", "promoter", "closed", "sandbox-runner", "closed", "api", "open"], out.replace("\n", ", "))


def sandbox() -> None:
    call = "import asyncio, json\nfrom iam_architect.tools import sandbox\n"
    policy = python("worker", call + "rego = open('/app/policies/retail/authz.rego').read()\nr = asyncio.run(sandbox.run('policy', [{'path': 'authz.rego', 'content': rego}]))\nprint(r.model_dump_json())")
    result = json.loads(policy.splitlines()[-1])
    expect("The baseline policy passes the human-written tests in the cluster's sandbox", result["status"] == "passed" and result["passed"] >= 20, {k: result[k] for k in ("status", "passed", "failed", "output")})
    hostile = '''
import os, pathlib, socket, subprocess, urllib.request
def refused(f):
    try: f()
    except Exception: return True
    return False
def test_no_internet(): assert refused(lambda: socket.create_connection(("1.1.1.1", 443), 3))
def test_no_cluster_api(): assert refused(lambda: socket.create_connection((os.environ.get("KUBERNETES_SERVICE_HOST", "10.43.0.1"), 443), 3))
def test_no_database(): assert refused(lambda: socket.create_connection(("postgres.iam-deps.svc", 5432), 3))
def test_no_cloud_metadata(): assert refused(lambda: urllib.request.urlopen("http://169.254.169.254/", timeout=3))
def test_no_service_account(): assert not pathlib.Path("/var/run/secrets/kubernetes.io").exists()
def test_not_root(): assert os.getuid() == 65534 and refused(lambda: os.setuid(0))
def test_root_file_system_is_read_only(): assert refused(lambda: pathlib.Path("/opt/x").write_text("x"))
def test_no_mount(): assert subprocess.run(["mount", "-t", "tmpfs", "x", "/mnt"], capture_output=True).returncode
def test_no_credentials_in_environment(): assert not [k for k in os.environ if k != "GPG_KEY" and ("KEY" in k or "PASSWORD" in k or "DATABASE" in k)]
def test_own_kernel(): assert "gvisor" in os.uname().release
'''
    out = json.loads(python("worker", call + f"r = asyncio.run(sandbox.run('python', [{{'path': 'test_escape.py', 'content': {hostile!r}}}]))\nprint(r.model_dump_json())").splitlines()[-1])
    expect("Code that tries to get out of the sandbox is stopped everywhere", out["status"] == "passed" and out["passed"] == 10, out["output"][-700:] or f"{out['passed']} attempts refused")
    bomb = "import os\ndef test_memory():\n    x = bytearray(2_000_000_000)\n    x[::4096] = b'1' * len(x[::4096])\n"
    out = json.loads(python("worker", call + f"r = asyncio.run(sandbox.run('python', [{{'path': 'test_bomb.py', 'content': {bomb!r}}}]))\nprint(r.model_dump_json())").splitlines()[-1])
    expect("A job that uses too much memory ends and counts as not passed", out["status"] != "passed", out["status"])
    left = kubectl("-n", "iam-sandbox", "get", "pods,configmaps", "-l", "app.kubernetes.io/name=sandbox-job", "-o", "name").split()
    expect("Nothing is left behind after the jobs", not left, len(left))
    bad = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": "bad", "namespace": "iam-sandbox"}, "spec": {"containers": [{"name": "x", "image": "x", "securityContext": {"privileged": True}}]}}
    token = iam("create", "token", "sandbox-runner")
    server = docker("exec", "-i", "iam-k3s-1", "kubectl", "--token", token, "--server=https://127.0.0.1:6443", "--certificate-authority=/var/lib/rancher/k3s/server/tls/server-ca.crt", "--kubeconfig=/dev/null",
                    "create", "-f", "-", text=json.dumps(bad), quiet=True, check=False)
    expect("Even the runner's own account cannot start a privileged pod", "created" not in server)
    can = [iam("auth", "can-i", verb, what, "-n", ns, "--as=system:serviceaccount:iam:sandbox-runner", check=False) for verb, what, ns in (("get", "secrets", "iam"), ("create", "pods", "iam"), ("get", "secrets", "iam-sandbox"), ("create", "pods", "iam-sandbox"))]
    expect("The runner's account works in the sandbox namespace only", can == ["no", "no", "no", "yes"], can)


def certificates() -> None:
    """Ask many times, because two copies answer in turn and both must have changed."""
    code = ("import hashlib, socket\nfrom iam_architect.core import tls\nfor name, port in (('opa', 8181), ('sandbox-runner', 8000)):\n    seen = set()\n    for _ in range(24):\n"
            "        with tls.context().wrap_socket(socket.create_connection((name, port)), server_hostname=name) as s: seen.add(hashlib.sha256(s.getpeercert(True)).hexdigest()[:12])\n    print(name, *sorted(seen))")

    def look() -> dict[str, set[str]]:
        return {line.split()[0]: set(line.split()[1:]) for line in python("worker", code).splitlines()}

    def pods() -> str:
        return iam("get", "pods", "-l", "app.kubernetes.io/name in (opa,sandbox-runner)", "-o", "jsonpath={range .items[*]}{.metadata.name}/{.status.containerStatuses[0].restartCount} {end}")

    before, running, began = look(), pods(), time.time()
    iam("delete", "secret", "opa-tls", "sandbox-runner-tls")
    after = before
    while time.time() - began < 240:
        time.sleep(8)
        after = look()
        if len(after) == 2 and all(not after[k] & before[k] for k in before):
            break
    expect("Renewed certificates are used without a restart", len(after) == 2 and all(not after[k] & before[k] for k in before) and running == pods(), f"after {round(time.time() - began)} seconds, {before} became {after}")


def jobs() -> None:
    # Two agents: the owner of one has an account in Keycloak, the owner of the other has left.
    sql("INSERT INTO app.registered_agents (id, organization_id, name, spiffe_id, owner, owner_account, purpose, tools, scopes, delegation, credential_reference, status, expires_at, proposer_id) "
        "SELECT gen_random_uuid(), o.id, a.name, 'spiffe://northstar.example/check/' || a.name || extract(epoch FROM now()), 'Check', a.account, 'Check', '[]', '[]', 'none', 'none', 'active', now() + interval '1 day', "
        "(SELECT id FROM app.users WHERE organization_id = o.id LIMIT 1) FROM app.organizations o, (VALUES ('check-present', 'maya'), ('check-left', 'someone-who-left')) a(name, account) WHERE o.slug = 'northstar'")
    for name in ("directory", "retention", "anchor", "backup"):
        good, log = run_cron(name)
        expect(f"Scheduled job {name}", good, log[:260])
    states = sql("SELECT string_agg(name || ' ' || status, ', ' ORDER BY name) FROM app.registered_agents WHERE name LIKE 'check-%'")
    expect("Only the agent whose owner has left is suspended", states == "check-left suspended, check-present active", states)
    sql("DELETE FROM app.registered_agents WHERE name LIKE 'check-%'")


def restore() -> None:
    """Restore the newest backup into an empty second database server and compare it with the original."""
    good, log = run_cron("backup")
    expect("A fresh backup exists", good, log[:200])
    kubectl("-n", "iam-deps", "delete", "pod,service", "restored", "--ignore-not-found", "--wait=true")
    iam("delete", "job", "restore", "restored-logins", "--ignore-not-found", "--wait=true")
    apply({"apiVersion": "v1", "kind": "Pod", "metadata": {"name": "restored", "namespace": "iam-deps", "labels": {"app": "restored"}}, "spec": {"securityContext": {"fsGroup": 999}, "containers": [{
        "name": "postgres", "image": "pgvector/pgvector:pg17", "imagePullPolicy": "IfNotPresent", "env": [{"name": "POSTGRES_PASSWORD", "valueFrom": {"secretKeyRef": {"name": "deps", "key": "DB_ADMIN_PASSWORD"}}}],
        "readinessProbe": {"exec": {"command": ["pg_isready", "-h", "127.0.0.1", "-U", "postgres"]}, "periodSeconds": 2}}]}},
        {"apiVersion": "v1", "kind": "Service", "metadata": {"name": "restored", "namespace": "iam-deps"}, "spec": {"selector": {"app": "restored"}, "ports": [{"port": 5432}]}})
    kubectl("-n", "iam-deps", "wait", "--for=condition=Ready", "pod/restored", "--timeout=90s")
    where = [{"name": "PGHOST", "value": "restored.iam-deps.svc"}, {"name": "PGUSER", "value": "postgres"}]
    apply(job("restored-logins", ["database-logins"], where, "database-logins"))
    iam("wait", "--for=condition=Complete", "job/restored-logins", "--timeout=90s")
    key = kubectl("-n", "iam-deps", "get", "secret", "backup-private-key", "-o", "jsonpath={.data.age\\.txt}")
    apply({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "restore-key", "namespace": "iam"}, "data": {"age.txt": key}})
    script = "set -e; for d in iam keycloak; do restore \"$(ls -t /backups/$d-*.dump.age | head -1)\" $d; done; restore \"$(ls -t /backups/iam-*.dump.age | head -1)\" iam && exit 1 || echo second restore refused"
    began = time.time()
    apply(job("restore", ["bash", "-c", script], [*where, {"name": "AGE_KEY_FILE", "value": "/key/age.txt"}], "database-logins",
              [{"name": "backups", "persistentVolumeClaim": {"claimName": "backups"}}, {"name": "key", "secret": {"secretName": "restore-key", "defaultMode": 0o440}}],
              [{"name": "backups", "mountPath": "/backups", "readOnly": True}, {"name": "key", "mountPath": "/key", "readOnly": True}]))
    iam("wait", "--for=condition=Complete", "job/restore", "--timeout=180s", check=False)
    log = iam("logs", "job/restore", check=False)
    expect("The encrypted backup is restored, and never over existing data", "second restore refused" in log, f"{round(time.time() - began)} seconds")
    iam("delete", "secret", "restore-key")
    count = "SELECT (SELECT count(*) FROM app.architecture_requests) || '/' || (SELECT count(*) FROM app.artifact_versions) || '/' || (SELECT count(*) FROM app.approval_records) || '/' || (SELECT count(*) FROM graph.checkpoints)"
    chain = "SELECT set_config('app.organization_id', id::text, false) FROM app.organizations WHERE slug = 'northstar'; SET ROLE iam_owner; SELECT checked || ' ' || coalesce(first_broken::text, 'intact') FROM audit.verify()"
    a, b = sql(count), sql(count, where="pod/restored")
    expect("Requests, versions, approvals and checkpoints are all there", a == b and not a.startswith("0/"), f"{a} and {b}")
    broken = sql(chain, where="pod/restored").splitlines()[-1]
    expect("The audit chain is intact after the restore", broken.endswith("intact") and not broken.startswith("0 "), broken)
    people = "SELECT count(*) FROM user_entity"
    expect("Keycloak's accounts are there", sql(people, "keycloak") == sql(people, "keycloak", "pod/restored"))
    guard = kubectl("-n", "iam-deps", "exec", "-i", "pod/restored", "--", "psql", "-U", "postgres", "-d", "iam", text="SET ROLE iam_owner; UPDATE audit.audit_events SET actor = 'x';", check=False)
    expect("The restored database still protects its evidence", "UPDATE" not in guard, "changing the audit trail is refused")
    kubectl("-n", "iam-deps", "delete", "pod,service", "restored")


def call_api(seconds: int, machine: str | None = None) -> str:
    """Calls the API from inside all the time and counts the answers. It runs in the web server's network position."""
    ask = ("import httpx, time\nfrom iam_architect.core import tls\nend, seen = time.time() + SECONDS, {}\nwhile time.time() < end:\n    try: s = httpx.get('https://api:8000/ready', verify=tls.context(), timeout=5).status_code\n"
           "    except httpx.HTTPError as e: s = type(e).__name__\n    seen[s] = seen.get(s, 0) + 1\n    time.sleep(0.1)\nprint(seen)").replace("SECONDS", str(seconds))
    pod = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": "caller", "labels": {"app.kubernetes.io/name": "web", "app.kubernetes.io/instance": "iam", "app.kubernetes.io/part-of": "iam-architect"}}, "spec": {
        "restartPolicy": "Never", **({"nodeName": machine} if machine else {}), "automountServiceAccountToken": False, "securityContext": {"runAsNonRoot": True, "runAsUser": 10001, "seccompProfile": {"type": "RuntimeDefault"}},
        "containers": [{"name": "caller", "image": f"iam-architect/backend:{VERSION}", "command": ["python", "-c", ask], "resources": {"requests": {"cpu": "100m", "memory": "128Mi"}},
                        "env": [{"name": "TRUST_DIR", "value": "/ca"}, {"name": "DATABASE_URL", "value": "x"}, {"name": "REDIS_URL", "value": "x"}],
                        "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}}, "volumeMounts": [{"name": "ca", "mountPath": "/ca"}]}],
        "volumes": [{"name": "ca", "secret": {"secretName": "internal-ca", "items": [{"key": "ca.crt", "path": "ca.crt"}]}}]}}
    iam("delete", "pod", "caller", "--ignore-not-found")
    iam("create", "-f", "-", text=json.dumps(pod))
    iam("wait", "pod/caller", "--for=jsonpath={.status.phase}=Succeeded", "--timeout=100s", check=False)
    out = iam("logs", "caller", check=False)
    iam("delete", "pod", "caller", "--wait=false")
    return out.strip()


def failures() -> None:
    """Take away one copy of everything, then a whole node, while calling the site all the time."""
    results: list[int] = []
    stop = threading.Event()

    def watch() -> None:
        while not stop.is_set():
            results.append(web())
            time.sleep(0.2)

    thread = threading.Thread(target=watch)
    thread.start()
    for name in ("web", "api", "opa", "sandbox-runner", "worker"):
        pod = iam("get", "pods", "-l", f"app.kubernetes.io/name={name}", "-o", "jsonpath={.items[0].metadata.name}")
        iam("delete", "pod", pod, "--wait=false")
        iam("rollout", "status", f"deploy/{name}", "--timeout=120s")
    stop.set()
    thread.join()
    bad = [r for r in results if r != 200]
    expect("The site answers while one copy of each service is replaced", not bad, f"{len(results)} calls, {len(bad)} failed")

    # The API itself, asked from inside: a call must be answered (401 without a token) although copies are restarted.
    iam("rollout", "restart", "deploy/api", "deploy/opa")
    out = call_api(40)
    expect("The API is ready all the time during a rolling restart of the API and the policy engine", out.strip().startswith("{200:") and out.count(":") == 1, out[-300:])
    for name in ("api", "opa"):
        iam("rollout", "status", f"deploy/{name}", "--timeout=180s")


def node() -> None:
    """Stop the second machine. Services with a copy on the first one must go on. Database, Redis and Keycloak have
    one copy each and stay on the first machine, because the chart expects them to be redundant already."""
    docker("stop", "-t", "1", AGENT)
    began, last_bad, results = time.time(), 0.0, []
    try:
        # Kubernetes needs about 40 seconds to notice. Until then, some calls go to copies that no longer exist.
        while time.time() - began < 180 and (time.time() - began < 60 or time.time() - began - last_bad < 25):
            results.append(web() == 200)
            if not results[-1]:
                last_bad = time.time() - began
            time.sleep(0.3)
        ended = time.time() - began
        expect("The site works without the lost machine", ended - last_bad >= 25, f"{results.count(False)} of {len(results)} calls failed, the last one after {round(last_bad)} seconds")
        out = call_api(20, SERVER)
        expect("So does the API with its policy engine, database and Redis", out.startswith("{200:") and out.count(":") == 1, out[-300:])
    finally:
        docker("start", AGENT)


GROUPS = {"state": state, "network": network, "sandbox": sandbox, "certificates": certificates, "jobs": jobs, "restore": restore, "failures": failures, "node": node}

if __name__ == "__main__":
    for chosen in sys.argv[1:] or [g for g in GROUPS if g != "node"]:
        print(f"--- {chosen}", flush=True)
        GROUPS[chosen]()
    sys.exit(failed > 0)
