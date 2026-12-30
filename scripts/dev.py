"""Start and manage the local platform. Needs Docker and Python 3.12 or later, nothing else.

  python scripts/dev.py up              core platform and sandbox
  python scripts/dev.py up --lab        also SPIRE, Vault and the sample applications
  python scripts/dev.py up --observe    also OpenTelemetry, Prometheus and Grafana
  python scripts/dev.py users           sample people and their password
  python scripts/dev.py demo            fill an empty database by running real workflows
  python scripts/dev.py test            tests inside a container on the platform's network
  python scripts/dev.py evals           score the workflow on evals/cases.json
  python scripts/dev.py load            measure response times under load
  python scripts/dev.py maintenance JOB   directory, retention, anchor or verify-anchors
  python scripts/dev.py status | logs SERVICE | down | reset
"""

import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
SECRETS = [
    "DB_ADMIN_PASSWORD", "DB_OWNER_PASSWORD", "DB_API_PASSWORD", "DB_WORKER_PASSWORD", "DB_PROMOTER_PASSWORD", "DB_LAB_PASSWORD", "DB_KEYCLOAK_PASSWORD", "DB_VAULT_PASSWORD", "DB_MAINTENANCE_PASSWORD",
    "REDIS_PASSWORD", "KEYCLOAK_ADMIN_PASSWORD", "WEB_CLIENT_SECRET", "STORE_CLIENT_SECRET", "LIFECYCLE_CLIENT_SECRET", "DIRECTORY_CLIENT_SECRET", "SESSION_KEY", "SANDBOX_KEY", "PROMOTER_KEY", "LAB_KEY", "VAULT_DEV_TOKEN", "GRAFANA_PASSWORD",
]
PEOPLE = [
    ("maya", "architect", "submits requirements"), ("daniel", "security reviewer", "approves designs"), ("rosa", "release manager", "promotes approved policies"),
    ("omar", "platform administrator", "revokes agents"), ("ines", "auditor", "reads evidence"), ("chris", "other organisation", "shows isolation"),
]


def settings() -> dict[str, str]:
    return dict(line.split("=", 1) for line in ENV.read_text().splitlines() if "=" in line and not line.startswith("#")) if ENV.exists() else {}


def ensure_env() -> None:
    known = settings()
    missing = [k for k in SECRETS if not known.get(k)]
    lines = [f"{k}={secrets.token_hex(24)}" for k in missing]
    if not known.get("DEMO_PASSWORD"):
        lines.append(f"DEMO_PASSWORD=Demo-{secrets.token_hex(5)}")
    if lines:
        with ENV.open("a", encoding="utf-8", newline="\n") as file:
            if not known:
                file.write("# Generated for this machine by scripts/dev.py. Never commit this file.\n")
            file.write("\n".join(lines) + "\n")
        print(f"Generated {len(lines)} local secrets in .env")


def compose(*args: str, check: bool = True) -> int:
    return subprocess.run(["docker", "compose", "--profile", "lab", "--profile", "observe", "--profile", "test", *args], cwd=ROOT, check=check).returncode


def up(options: list[str]) -> None:
    ensure_env()
    profiles = [x for name in ("lab", "observe") if f"--{name}" in options for x in ("--profile", name)]
    base = ["docker", "compose", *profiles]
    env = os.environ | ({"OTLP_ENDPOINT": "http://otel-collector:4318"} if "--observe" in options else {})
    if "--no-build" not in options:
        subprocess.run([*base, "build"], cwd=ROOT, check=True, env=env)
    # An existing database gets logins that a newer version needs.
    subprocess.run([*base, "up", "--detach", "--wait", "postgres"], cwd=ROOT, check=True, env=env)
    subprocess.run([*base, "exec", "-T", "postgres", "bash", "/docker-entrypoint-initdb.d/init.sh"], cwd=ROOT, check=True, env=env)
    subprocess.run([*base, "up", "--detach"], cwd=ROOT, check=True, env=env)
    for _ in range(60):
        try:
            if urllib.request.urlopen("http://localhost:3000/login", timeout=3).status == 200:
                print("\nReady: http://localhost:3000")
                if "--lab" in options:
                    print("Store portal: http://localhost:3001   Supplier portal: http://localhost:3002")
                if "--observe" in options:
                    print("Grafana: http://localhost:3003 (user admin, GRAFANA_PASSWORD in .env)")
                return users()
        except OSError:
            time.sleep(2)
    sys.exit("The web application did not answer. Run: python scripts/dev.py status")


def users() -> None:
    password = settings().get("DEMO_PASSWORD", "run 'up' first")
    print(f"\nSample people, all with password: {password}")
    for name, role, does in PEOPLE:
        print(f"  {name:<8} {role:<24} {does}")


def main() -> None:
    if not shutil.which("docker"):
        sys.exit("Docker is required.")
    command, *rest = sys.argv[1:] or ["help"]
    if command == "up":
        up(rest)
    elif command == "users":
        users()
    elif command == "status":
        compose("ps")
    elif command == "logs":
        compose("logs", "--tail=100", *rest)
    elif command == "down":
        compose("down")
    elif command == "reset":
        if input("Delete all local data of this project? Type yes: ") == "yes":
            compose("down", "--volumes")
    elif command == "test":
        sys.exit(compose("run", "--rm", "--build", "--no-deps", "tests", *rest, check=False))
    elif command == "maintenance":
        sys.exit(subprocess.run(["docker", "compose", "--profile", "maintenance", "run", "--rm", "--no-deps", "maintenance", *rest], cwd=ROOT).returncode)
    elif command in ("demo", "evals", "load"):
        module = {"demo": "tests.fill_demo", "evals": "tests.run_evals", "load": "tests.load"}[command]
        sys.exit(compose("run", "--rm", "--no-deps", "tests", "python", "-m", module, *rest, check=False))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
