"""A two-node Kubernetes test cluster in Docker with the production chart. Needs Docker only and about 6 GB of memory,
so stop the local platform first: python scripts/dev.py down

  python scripts/cluster.py up         create the cluster, build and load the images, install everything
  python scripts/cluster.py images     build and load the images again
  python scripts/cluster.py install    install or upgrade the chart
  python scripts/cluster.py password   password of the sample people in this cluster
  python scripts/cluster.py kubectl ...
  python scripts/cluster.py down       delete the cluster and everything in it
"""

import base64
import bz2
import hashlib
import json
import secrets
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "infra" / "cluster-test"
K3S = "rancher/k3s:v1.37.4-k3s1"
CERT_MANAGER = "https://github.com/cert-manager/cert-manager/releases/download/v1.22.0/cert-manager.yaml"
GVISOR = "https://storage.googleapis.com/gvisor/releases/release/latest/x86_64"
SERVER, AGENT, NET = "iam-k3s-1", "iam-k3s-2", "iam-k3s"
VERSION = "0.2.0"
BUILDS = {
    "backend": ["-f", "backend/Dockerfile", "--target", "runtime", "."], "web": ["frontend"], "sandbox-job": ["-f", "sandbox/job/Dockerfile", "."],
    "sandbox-runner-k8s": ["-f", "sandbox/Dockerfile", "--target", "kubernetes", "."], "ops": ["-f", "infra/ops/Dockerfile", "."],
}
THIRD_PARTY = ["pgvector/pgvector:pg17", "redis:7.4-alpine", "keycloak/keycloak:26.8.4"]


def docker(*args: str, text: str | None = None, quiet: bool = False, check: bool = True) -> str:
    done = subprocess.run(["docker", *args], cwd=ROOT, input=text, text=True, encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.PIPE if quiet else None)
    if check and done.returncode:
        raise SystemExit(f"docker {args[0]} failed: {(done.stderr or done.stdout or '')[-1500:]}")
    return done.stdout


def kubectl(*args: str, text: str | None = None, check: bool = True) -> str:
    return docker("exec", "-i", SERVER, "kubectl", *args, text=text, check=check, quiet=not check)


def apply(*objects: dict) -> None:
    kubectl("apply", "-f", "-", text="\n---\n".join(json.dumps(o) for o in objects))


def secret(namespace: str, name: str, **values: str) -> dict:
    return {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": name, "namespace": namespace}, "stringData": values}


def nodes() -> None:
    docker("network", "create", NET, quiet=True, check=False)
    token = secrets.token_hex(16)
    common = ["run", "-d", "--privileged", "--network", NET, "--tmpfs", "/run", "--tmpfs", "/var/run", "-e", f"K3S_TOKEN={token}"]
    docker(*common, "--name", SERVER, "--hostname", SERVER, "-p", "127.0.0.1:8443:443", K3S, "server", "--kube-apiserver-arg=audit-log-path=-", "--secrets-encryption")
    docker(*common, "--name", AGENT, "--hostname", AGENT, "-e", f"K3S_URL=https://{SERVER}:6443", K3S, "agent")
    ready()


def ready() -> None:
    for _ in range(90):
        if kubectl("get", "nodes", "--no-headers", check=False).count(" Ready") == 2:
            return
        time.sleep(2)
    raise SystemExit("the nodes did not become ready")


def gvisor() -> None:
    """Generated code gets a kernel of its own instead of the node's."""
    template = '{{ template "base" . }}\n\n[plugins.\'io.containerd.cri.v1.runtime\'.containerd.runtimes.runsc]\n  runtime_type = "io.containerd.runsc.v1"\n'
    archive = urllib.request.urlopen(f"{GVISOR}/gvisor.tar.bz2", timeout=120).read()
    if hashlib.sha512(archive).hexdigest() != urllib.request.urlopen(f"{GVISOR}/gvisor.tar.bz2.sha512", timeout=30).read().decode().split()[0]:
        raise SystemExit("gVisor does not match its checksum")
    for node in (SERVER, AGENT):
        subprocess.run(["docker", "cp", "-", f"{node}:/bin"], input=bz2.decompress(archive), check=True)
        docker("exec", "-i", node, "sh", "-c", "cat > /var/lib/rancher/k3s/agent/etc/containerd/config-v3.toml.tmpl", text=template)
        docker("restart", node)
    time.sleep(5)
    ready()
    apply({"apiVersion": "node.k8s.io/v1", "kind": "RuntimeClass", "metadata": {"name": "gvisor"}, "handler": "runsc"})


def images() -> None:
    for name, args in BUILDS.items():
        print(f"building {name}", flush=True)
        docker("build", "-q", "-t", f"iam-architect/{name}:{VERSION}", *args)
    load([f"iam-architect/{n}:{VERSION}" for n in BUILDS])


def load(names: list[str]) -> None:
    for name in names:
        if not name.startswith("iam-architect/"):
            docker("pull", "-q", name)
    for node in (SERVER, AGENT):
        save = subprocess.Popen(["docker", "save", *names], stdout=subprocess.PIPE)
        subprocess.run(["docker", "exec", "-i", node, "ctr", "-n", "k8s.io", "images", "import", "-"], stdin=save.stdout, check=True, stdout=subprocess.DEVNULL)
        if save.wait():
            raise SystemExit("the images could not be loaded")


def dependencies() -> None:
    apply(*({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": n}} for n in ("iam", "iam-deps")))
    kubectl("label", "namespace", "iam", "pod-security.kubernetes.io/enforce=restricted", "--overwrite")
    kubectl("apply", "-f", CERT_MANAGER)
    # The way in and the names need two copies on two machines like everything else. k3s starts one of each.
    spread = {"maxSkew": 1, "topologyKey": "kubernetes.io/hostname", "whenUnsatisfiable": "DoNotSchedule", "matchLabelKeys": ["pod-template-hash"]}
    for name, labels in (("traefik", {"app.kubernetes.io/name": "traefik"}), ("coredns", {"k8s-app": "kube-dns"})):
        kubectl("-n", "kube-system", "patch", "deploy", name, "-p", json.dumps({"spec": {"replicas": 2, "template": {"spec": {"topologySpreadConstraints": [{**spread, "labelSelector": {"matchLabels": labels}}]}}}}))
        kubectl("-n", "kube-system", "rollout", "status", f"deploy/{name}", "--timeout=120s")
    kubectl("-n", "cert-manager", "wait", "--for=condition=Available", "deploy", "--all", "--timeout=240s")
    key = {k: secrets.token_hex(24) for k in ("admin", "owner", "api", "worker", "promoter", "maintenance", "backup", "keycloak", "redis", "web", "directory", "session", "sandbox", "promoter_key")}
    password = f"Demo-{secrets.token_hex(5)}"
    openssl = lambda *a, text=None: docker("run", "--rm", "-i", "--entrypoint", "openssl", K3S_TOOLS, *a, text=text)  # noqa: E731
    signing = openssl("genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072")
    public = openssl("pkey", "-pubout", text=signing)
    anchor = openssl("genpkey", "-algorithm", "ed25519")
    age = docker("run", "--rm", f"iam-architect/ops:{VERSION}", "age-keygen", quiet=True)
    recipient = age.split("public key: ")[1].split()[0]

    tls = "sslmode=verify-full&sslrootcert=/etc/iam/ca/extra.crt"
    base = "postgres.iam-deps.svc:5432/iam"
    db = lambda role, kind="+psycopg", extra="": f"postgresql{kind}://iam_{role}:{key[role]}@{base}?{tls}{extra}"  # noqa: E731
    graph = "&options=-csearch_path%3Dgraph"
    redis = f"rediss://:{key['redis']}@redis.iam-deps.svc:6379"
    redis_ca = "?ssl_ca_certs=/etc/iam/ca/extra.crt"
    realm = (ROOT / "infra/keycloak/northstar-realm.json").read_text("utf-8").replace("http://localhost:3000", "https://iam.northstar.test")
    apply(
        secret("iam-deps", "deps", DB_ADMIN_PASSWORD=key["admin"], REDIS_PASSWORD=key["redis"]),
        secret("iam-deps", "keycloak", KC_DB_PASSWORD=key["keycloak"], KC_BOOTSTRAP_ADMIN_USERNAME="admin", KC_BOOTSTRAP_ADMIN_PASSWORD=secrets.token_hex(16),
               DEMO_PASSWORD=password, WEB_CLIENT_SECRET=key["web"], DIRECTORY_CLIENT_SECRET=key["directory"]),
        {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "realm", "namespace": "iam-deps"}, "data": {"northstar-realm.json": realm}},
        secret("iam", "database-logins", PGPASSWORD=key["admin"], **{f"DB_{r.upper()}_PASSWORD": key[r] for r in ("owner", "api", "worker", "promoter", "maintenance", "backup", "keycloak")}),
        secret("iam", "iam-architect-api", DATABASE_URL=db("api"), REDIS_URL=f"{redis}/0{redis_ca}", SANDBOX_KEY=key["sandbox"], PROMOTER_KEY=key["promoter_key"]),
        secret("iam", "iam-architect-worker", DATABASE_URL=db("worker"), CHECKPOINT_URL=db("worker", "", graph), REDIS_URL=f"{redis}/0{redis_ca}", SANDBOX_KEY=key["sandbox"]),
        secret("iam", "iam-architect-promoter", DATABASE_URL=db("promoter"), REDIS_URL=f"{redis}/0{redis_ca}", PROMOTER_KEY=key["promoter_key"]),
        secret("iam", "iam-architect-web", REDIS_URL=f"{redis}/1", WEB_CLIENT_SECRET=key["web"], SESSION_KEY=key["session"]),
        secret("iam", "iam-architect-sandbox", SANDBOX_KEY=key["sandbox"]),
        secret("iam", "iam-architect-migrate", DATABASE_URL=db("owner"), CHECKPOINT_URL=db("owner", "", graph)),
        secret("iam", "iam-architect-maintenance", DATABASE_URL=db("maintenance"), DIRECTORY_CLIENT_SECRET=key["directory"]),
        secret("iam", "iam-architect-backup", PGPASSWORD=key["backup"]),
        secret("iam", "iam-architect-signing", **{"private.pem": signing}),
        secret("iam", "iam-architect-anchor", **{"private.pem": anchor}),
        # Kept in the test cluster so that the restore test can use it. In production this key stays outside.
        secret("iam-deps", "backup-private-key", **{"age.txt": age}),
        {"apiVersion": "v1", "kind": "ConfigMap", "metadata": {"name": "install", "namespace": "iam-deps"}, "data": {"public.pem": public, "recipient": recipient}},
    )
    kubectl("apply", "-f", "-", text=(CONF / "dependencies.yaml").read_text("utf-8"))
    kubectl("-n", "iam-deps", "wait", "--for=condition=Ready", "certificate", "--all", "--timeout=120s")
    kubectl("-n", "iam-deps", "rollout", "status", "deploy/postgres", "deploy/redis", "--timeout=240s")
    ca = kubectl("-n", "iam-deps", "get", "secret", "database-tls", "-o", "jsonpath={.data.ca\\.crt}")
    apply({"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "test-ca", "namespace": "iam"}, "data": {"ca.crt": ca}})
    apply(job("database-logins", ["database-logins"], [{"name": "PGHOST", "value": "postgres.iam-deps.svc"}, {"name": "PGUSER", "value": "postgres"}, {"name": "PGSSLMODE", "value": "verify-full"},
                                                       {"name": "PGSSLROOTCERT", "value": "/etc/iam/ca/ca.crt"}], "database-logins"))
    kubectl("-n", "iam", "wait", "--for=condition=Complete", "job/database-logins", "--timeout=120s")
    kubectl("-n", "iam-deps", "rollout", "status", "deploy/keycloak", "--timeout=400s")


def job(name: str, command: list[str], env: list[dict], env_secret: str, volumes: list[dict] = [], mounts: list[dict] = []) -> dict:  # noqa: B006
    """A one-time job with the operations image."""
    return {"apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": name, "namespace": "iam"}, "spec": {"backoffLimit": 3, "ttlSecondsAfterFinished": 600, "template": {"spec": {
        "restartPolicy": "Never", "securityContext": {"runAsNonRoot": True, "runAsUser": 10001, "fsGroup": 10001, "seccompProfile": {"type": "RuntimeDefault"}},
        "containers": [{"name": "main", "image": f"iam-architect/ops:{VERSION}", "command": command, "env": env, "envFrom": [{"secretRef": {"name": env_secret}}],
                        "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True, "capabilities": {"drop": ["ALL"]}},
                        "volumeMounts": [{"name": "ca", "mountPath": "/etc/iam/ca"}, {"name": "tmp", "mountPath": "/tmp"}, *mounts]}],
        "volumes": [{"name": "ca", "secret": {"secretName": "test-ca"}}, {"name": "tmp", "emptyDir": {}}, *volumes]}}}}


K3S_TOOLS = f"iam-architect/ops:{VERSION}"


def install() -> None:
    data = json.loads(kubectl("-n", "iam-deps", "get", "configmap", "install", "-o", "json"))["data"]
    api = json.loads(kubectl("get", "endpointslices", "kubernetes", "-o", "json"))["endpoints"][0]["addresses"] + [kubectl("get", "service", "kubernetes", "-o", "jsonpath={.spec.clusterIP}")]
    kubeconfig = docker("exec", SERVER, "cat", "/etc/rancher/k3s/k3s.yaml")
    extra = json.dumps({"bundlePublicKey": data["public.pem"], "backup": {"recipient": data["recipient"]}, "networkPolicy": {"apiServer": {"cidrs": [f"{a}/32" for a in api]}}})
    script = "umask 077; mkdir -p /tmp/h; echo \"$KUBE\" | base64 -d > /tmp/h/config; echo \"$EXTRA\" | base64 -d > /tmp/h/extra.json; " \
             "KUBECONFIG=/tmp/h/config helm upgrade --install iam /chart -n iam -f /conf/values.yaml -f /tmp/h/extra.json --timeout 8m"
    b64 = lambda s: base64.b64encode(s.encode()).decode()  # noqa: E731
    print(docker("run", "--rm", "--network", f"container:{SERVER}", "-e", f"KUBE={b64(kubeconfig)}", "-e", f"EXTRA={b64(extra)}", "-v", f"{ROOT / 'infra/helm/iam-architect'}:/chart:ro",
                 "-v", f"{CONF}:/conf:ro", "--entrypoint", "sh", "alpine/helm:3.19.0", "-c", script))
    # Not "helm --wait": the volumes for backups and anchors appear only when their first job runs, and Helm would wait for them.
    for name in ("promoter", "opa", "sandbox-runner", "api", "worker", "web"):
        kubectl("-n", "iam", "rollout", "status", f"deploy/{name}", "--timeout=300s")


def main() -> None:
    command, *rest = sys.argv[1:] or ["help"]
    if command == "up":
        nodes()
        gvisor()
        images()
        load(THIRD_PARTY)
        dependencies()
        install()
        print("Installed. Check it with: python scripts/cluster_checks.py")
    elif command in ("nodes", "gvisor", "images", "dependencies", "install"):
        globals()[command]()
    elif command == "load":
        load(THIRD_PARTY)
    elif command == "password":
        print(base64.b64decode(kubectl("-n", "iam-deps", "get", "secret", "keycloak", "-o", "jsonpath={.data.DEMO_PASSWORD}")).decode())
    elif command == "kubectl":
        print(kubectl(*rest), end="")
    elif command == "down":
        docker("rm", "-f", "-v", SERVER, AGENT, quiet=True, check=False)
        docker("network", "rm", NET, quiet=True, check=False)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
