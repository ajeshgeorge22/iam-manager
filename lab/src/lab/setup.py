"""Register the lab's workloads in SPIRE and configure Vault. Repeats, because Vault's development mode forgets everything on restart."""

import json
import os
import subprocess
import time
from pathlib import Path

import httpx
import psycopg

DOMAIN = "spiffe://northstar.example"
NODE = f"{DOMAIN}/node/lab"
WORKLOADS = {"inventory-api": f"{DOMAIN}/service/inventory-api", "replenishment-agent": f"{DOMAIN}/agent/replenishment"}

TABLES = """
CREATE TABLE IF NOT EXISTS stock (store text, sku text, name text, quantity int NOT NULL, PRIMARY KEY (store, sku));
CREATE TABLE IF NOT EXISTS orders (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, store text NOT NULL, sku text NOT NULL, quantity int NOT NULL,
  created_by text NOT NULL, approved_by text, created_at timestamptz NOT NULL DEFAULT now());
INSERT INTO stock VALUES ('0412','LMP-100','Desk lamp',14), ('0412','KTL-220','Kettle',3), ('0413','LMP-100','Desk lamp',41), ('0413','KTL-220','Kettle',9), ('0977','LMP-100','Desk lamp',22)
  ON CONFLICT DO NOTHING;
GRANT USAGE ON SCHEMA public TO inventory_app;
GRANT SELECT ON stock TO inventory_app;
GRANT SELECT, INSERT, UPDATE (approved_by) ON orders TO inventory_app;
"""


def spire(*args: str) -> str:
    done = subprocess.run(["spire-server", *args, "-socketPath", "/run/spire/admin/api.sock", "-output", "json"], capture_output=True, text=True, timeout=20)
    if done.returncode and "already exists" not in (done.stdout + done.stderr).lower():
        raise RuntimeError(done.stderr or done.stdout)
    return done.stdout


def register() -> None:
    known = {(e["spiffe_id"]["path"]) for e in json.loads(spire("entry", "show")).get("entries", [])}
    if "/node/lab" not in known:
        spire("entry", "create", "-node", "-spiffeID", NODE, "-selector", "x509pop:subject:cn:docker-host")
    for service, identity in WORKLOADS.items():
        if identity.removeprefix(DOMAIN) not in known:
            spire("entry", "create", "-parentID", NODE, "-spiffeID", identity, "-jwtSVIDTTL", "300", "-x509SVIDTTL", "600",
                  "-selector", f"docker:label:com.docker.compose.service:{service}", "-selector", f"docker:label:com.docker.compose.project:{os.environ['PROJECT']}")
            print("registered", identity, flush=True)


def configure_vault() -> None:
    with httpx.Client(base_url="http://vault:8200/v1", headers={"X-Vault-Token": os.environ["VAULT_TOKEN"]}, timeout=15) as vault:
        def write(path: str, body: dict) -> None:
            vault.post(path, json=body).raise_for_status()

        if vault.get("/sys/policies/acl/ready").status_code == 200:
            return
        # Vault's own SPIFFE login is an Enterprise feature. The JWT method checks the same signed identity.
        write("/sys/auth/spire", {"type": "jwt"})
        write("/auth/spire/config", {"jwks_url": "http://spire-oidc:8090/keys", "bound_issuer": "http://spire-oidc:8090", "jwt_supported_algs": ["ES256"]})
        for role, identity, policy in (("inventory-api", WORKLOADS["inventory-api"], "inventory-database"), ("replenishment", WORKLOADS["replenishment-agent"], "agent-certificate")):
            write(f"/auth/spire/role/{role}", {"role_type": "jwt", "user_claim": "sub", "bound_audiences": ["vault"], "bound_subject": identity, "token_policies": [policy], "token_ttl": "10m", "token_max_ttl": "10m"})
        write("/sys/policies/acl/inventory-database", {"policy": 'path "database/creds/inventory" { capabilities = ["read"] }'})
        write("/sys/policies/acl/agent-certificate", {"policy": 'path "pki/issue/agent" { capabilities = ["update"] }'})

        write("/sys/mounts/database", {"type": "database"})
        write("/database/config/lab", {"plugin_name": "postgresql-database-plugin", "allowed_roles": ["inventory"], "username": "vault_admin", "password": os.environ["DB_VAULT_PASSWORD"],
                                       "connection_url": "postgresql://{{username}}:{{password}}@postgres:5432/lab?sslmode=disable"})
        write("/database/roles/inventory", {"db_name": "lab", "default_ttl": "5m", "max_ttl": "15m", "creation_statements": [
            "CREATE ROLE \"{{name}}\" LOGIN PASSWORD '{{password}}' VALID UNTIL '{{expiration}}' IN ROLE inventory_app;"]})

        write("/sys/mounts/pki", {"type": "pki", "config": {"max_lease_ttl": "720h"}})
        write("/pki/root/generate/internal", {"common_name": "Northstar lab agents", "ttl": "720h", "key_type": "ec", "key_bits": 256})
        write("/pki/roles/agent", {"allow_any_name": False, "require_cn": False, "allowed_uri_sans": [WORKLOADS["replenishment-agent"]], "key_type": "ec", "key_bits": 256, "max_ttl": "10m", "ttl": "10m", "server_flag": False})
        write("/sys/audit/stdout", {"type": "file", "options": {"file_path": "stdout"}})
        write("/sys/policies/acl/ready", {"policy": 'path "none" { capabilities = ["deny"] }'})
        print("vault configured", flush=True)


def tables() -> None:
    with psycopg.connect(os.environ["LAB_DATABASE_URL"], autocommit=True) as db:
        db.execute(TABLES)


def main() -> None:
    ready = Path("/tmp/ready")
    while True:
        try:
            if not ready.exists():
                tables()
            register()
            configure_vault()
            ready.touch()
        except (RuntimeError, OSError, httpx.HTTPError, psycopg.Error, subprocess.SubprocessError, ValueError) as error:
            print("not ready yet:", str(error)[:300], flush=True)
        time.sleep(15 if ready.exists() else 2)


if __name__ == "__main__":
    main()
