"""Checks on the test cluster from scripts/cluster.py. It breaks things on purpose, so never use it on a real cluster.

  python scripts/cluster_checks.py               all groups
  python scripts/cluster_checks.py network       one group: state, network, sandbox, certificates, jobs, restore, failures
"""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cluster import AGENT, VERSION, apply, docker, job, kubectl

failed = 0


def expect(name: str, good: bool, detail: object = "") -> None:
    global failed
    failed += not good
    print(f"{'pass' if good else 'FAIL'}  {name}{f': {detail}' if detail != '' else ''}", flush=True)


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
    expect("The sandbox runner reaches only the cluster's API", seen["opa"] == "closed" and seen["1.1.1.1"] == "closed" and seen["kubernetes.default.svc"] == "open", seen)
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
def test_no_credentials_in_environment(): assert not [k for k in os.environ if "KEY" in k or "PASSWORD" in k or "DATABASE" in k]
def test_own_kernel(): assert "gVisor" in pathlib.Path("/proc/version").read_text() or "gVisor" in subprocess.run(["dmesg"], capture_output=True, text=True).stdout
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
    look = "import ssl, hashlib\nfrom iam_architect.core import tls\nimport socket\ns = tls.context().wrap_socket(socket.create_connection(('opa', 8181)), server_hostname='opa')\nprint(s.version(), hashlib.sha256(s.getpeercert(True)).hexdigest()[:12])"
    peek = look.replace("'opa', 8181", "'sandbox-runner', 8000").replace("server_hostname='opa'", "server_hostname='sandbox-runner'")
    before = {"opa": python("worker", look), "runner": python("worker", peek)}
    started = iam("get", "pods", "-l", "app.kubernetes.io/name in (opa,sandbox-runner)", "-o", "jsonpath={.items[*].metadata.name}")
    iam("delete", "secret", "opa-tls", "sandbox-runner-tls")
    after = before
    for _ in range(50):
        time.sleep(5)
        after = {"opa": python("worker", look), "runner": python("worker", peek)}
        # Both copies must show the new certificate, so look several times.
        if all(python("worker", c) not in ("", before[k]) for k, c in (("opa", look), ("runner", peek)) for _ in range(3)):
            break
    same = started == iam("get", "pods", "-l", "app.kubernetes.io/name in (opa,sandbox-runner)", "-o", "jsonpath={.items[*].metadata.name}")
    expect("Renewed certificates are used without a restart", all(after[k] and after[k] != before[k] for k in before) and same, {"before": before, "after": after})


def jobs() -> None:
    for name in ("directory", "retention", "anchor", "backup"):
        good, log = run_cron(name)
        expect(f"Scheduled job {name}", good, log[:260])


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
    ask = ("import httpx, time\nfrom iam_architect.core import tls\nend, seen = time.time() + 40, {}\nwhile time.time() < end:\n    try: s = httpx.get('https://api:8000/ready', verify=tls.context(), timeout=5).status_code\n"
           "    except httpx.HTTPError as e: s = type(e).__name__\n    seen[s] = seen.get(s, 0) + 1\n    time.sleep(0.1)\nprint(seen)")
    # The promoter may not call the API, so this runs in the web server's network position.
    out = iam("run", "caller", "--rm", "-i", "--quiet", "--restart=Never", f"--image=iam-architect/backend:{VERSION}", "--labels=app.kubernetes.io/name=web,app.kubernetes.io/instance=iam,app.kubernetes.io/part-of=iam-architect", "--overrides", json.dumps({"spec": {
        "securityContext": {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}}, "containers": [{"name": "caller", "image": f"iam-architect/backend:{VERSION}", "stdin": True, "command": ["python", "-c", ask],
        "env": [{"name": "TRUST_DIR", "value": "/ca"}, {"name": "DATABASE_URL", "value": "x"}, {"name": "REDIS_URL", "value": "x"}], "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
        "volumeMounts": [{"name": "ca", "mountPath": "/ca"}]}], "volumes": [{"name": "ca", "secret": {"secretName": "internal-ca", "items": [{"key": "ca.crt", "path": "ca.crt"}]}}]}}), check=False)
    expect("The API is ready all the time during a rolling restart of the API and the policy engine", out.strip().startswith("{200:") and out.count(":") == 1, out[-300:])
    for name in ("api", "opa"):
        iam("rollout", "status", f"deploy/{name}", "--timeout=180s")


def node() -> None:
    """Stop the second machine. Services with a copy on the first one must go on."""
    keep = kubectl("-n", "iam-deps", "get", "pods", "-o", "jsonpath={range .items[*]}{.metadata.labels.app}={.spec.nodeName} {end}")
    docker("stop", "-t", "1", AGENT)
    began, first = time.time(), None
    try:
        good = 0
        while time.time() - began < 150 and good < 20:
            good = good + 1 if web() == 200 else 0
            if good == 1:
                first = time.time() - began
            time.sleep(0.5)
        expect("The site answers again after a node is lost", good >= 20, f"after {round(first or 0)} seconds. Dependencies ran on: {keep}")
    finally:
        docker("start", AGENT)


GROUPS = {"state": state, "network": network, "sandbox": sandbox, "certificates": certificates, "jobs": jobs, "restore": restore, "failures": failures, "node": node}

if __name__ == "__main__":
    for chosen in sys.argv[1:] or [g for g in GROUPS if g != "node"]:
        print(f"--- {chosen}", flush=True)
        GROUPS[chosen]()
    sys.exit(failed > 0)
