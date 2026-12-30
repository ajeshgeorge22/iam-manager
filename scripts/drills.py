"""Break the running platform on purpose and check that it fails safely. Stops and restarts containers of this project only.

  python scripts/drills.py            all drills
  python scripts/drills.py worker     one drill: worker, opa, tamper, audit, expired
"""

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLICY = "Design an authorization framework for store APIs using RBAC, ABAC, least privilege and separation of duties."
failed = 0


def compose(*args: str, text: str | None = None) -> str:
    done = subprocess.run(["docker", "compose", "--profile", "lab", "--profile", "test", *args], cwd=ROOT, input=text, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise RuntimeError(done.stderr[-600:] or done.stdout[-600:])
    return done.stdout.strip()


def sql(statement: str) -> str:
    """As the database superuser. This stands for an attacker or administrator with full control of PostgreSQL."""
    return compose("exec", "-T", "postgres", "psql", "-U", "postgres", "-d", "iam", "-qAt", "-v", "ON_ERROR_STOP=1", text=statement)


def people(code: str) -> dict:
    """Run a few lines as the sample people, in the test container. The last printed line is JSON."""
    source = "import json, httpx\nfrom tests.platform_client import Person\nmaya, daniel, rosa, ines = (Person(n) for n in ('maya', 'daniel', 'rosa', 'ines'))\n" + code
    return json.loads(compose("run", "--rm", "--no-deps", "-T", "tests", "python", "-", text=source).splitlines()[-1])


def expect(name: str, good: bool, detail: object) -> None:
    global failed
    failed += not good
    print(f"{'pass' if good else 'FAIL'}  {name}: {detail}", flush=True)


def worker() -> None:
    request = people(f"print(json.dumps(maya.submit({POLICY!r})))")
    for _ in range(60):
        if int(sql(f"SELECT count(*) FROM app.agent_executions WHERE request_id = '{request}' AND status IN ('succeeded', 'completed')") or 0) >= 3:
            break
        time.sleep(0.3)
    compose("kill", "worker")
    before = sql(f"SELECT count(*) FROM app.agent_executions WHERE request_id = '{request}' AND finished_at IS NOT NULL AND error IS NULL")
    compose("up", "-d", "--no-deps", "worker")
    after = people(f"r = maya.wait('{request}', 'awaiting_approval', seconds=90); print(json.dumps(r['status']))")
    repeated = sql(f"SELECT count(*) FROM (SELECT agent FROM app.agent_executions WHERE request_id = '{request}' AND agent = 'supervisor' AND error IS NULL AND finished_at IS NOT NULL) x")
    expect("A killed worker continues where it stopped", after == "awaiting_approval", f"{before} runs were kept, status is {after}, supervisor ran {repeated} times")
    people(f"print(json.dumps(maya.post('/architecture/requests/{request}/cancel').status_code))")


def opa() -> None:
    compose("stop", "opa")
    try:
        seen = people("def code(r): return r.status_code\nout = {'dashboard': code(maya.call('GET', '/dashboard/summary')), 'submit': code(maya.post('/architecture/requests', {'text': 'Design an authorization framework for our enterprise APIs with RBAC.'}))}\nprint(json.dumps(out))")
        expect("Without OPA the platform refuses everything", all(s in (403, 503) for s in seen.values()), seen)
        shop = compose("exec", "-T", "replenishment-agent", "python", "-c", "import httpx; u='http://127.0.0.1:8000/steps/'; httpx.post(u+'token'); print(httpx.post(u+'read-own-store', timeout=20).json()['status'])")
        expect("Without OPA the inventory service refuses its agent", shop == "503", shop)
    finally:
        compose("up", "-d", "--no-deps", "opa")
    time.sleep(3)
    back = people("print(json.dumps(maya.call('GET', '/dashboard/summary').status_code))")
    expect("Service returns when OPA returns", back == 200, back)


def approved_policy() -> str:
    """A policy version that a reviewer approved as part of its design and that waits for promotion."""
    return people(f"i = maya.submit({POLICY!r})\nmaya.wait(i, 'awaiting_approval')\ndaniel.decide(i, 'approve', 'Drill').raise_for_status()\nmaya.wait(i, 'completed')\nprint(json.dumps(rosa.pending(i, 'promotion')['version']['version_id']))")


def promote(version: str) -> dict:
    return people(f"live = rosa.get('/policies')['live']['release']\nv = rosa.get('/artifacts/versions/{version}')\nr = rosa.post('/artifacts/versions/{version}/promote', {{'sha256': v['sha256']}})\n"
                  "print(json.dumps({'status': r.status_code, 'detail': r.json().get('detail') or r.json().get('title'), 'intact': v['intact'], 'live_unchanged': rosa.get('/policies')['live']['release'] == live}))")


def tamper() -> None:
    version = approved_policy()
    original = sql(f"SELECT content::text FROM app.artifact_versions WHERE id = '{version}'")
    edit = "SET session_replication_role = replica; UPDATE app.artifact_versions SET content = {} WHERE id = '" + version + "';"
    sql(edit.format("jsonb_set(content, '{rego}', to_jsonb(replace(content->>'rego', 'default decision := {\"allow\": false', 'default decision := {\"allow\": true')))"))
    result = promote(version)
    expect("A policy changed inside the database after approval is not released", result["status"] == 409 and not result["intact"] and result["live_unchanged"], result)
    sql(edit.format("$drill$" + original + "$drill$::jsonb"))


def expired() -> None:
    version = approved_policy()
    sql(f"UPDATE app.approval_requests SET expires_at = now() - interval '1 minute' WHERE artifact_version_id = '{version}'")
    result = promote(version)
    expect("An expired approval cannot be used", result["status"] in (403, 409) and result["live_unchanged"], result)


def audit() -> None:
    verify = "print(json.dumps(ines.get('/audit/verify')))"
    first = people(verify)
    row = sql("SELECT seq || '|' || actor FROM audit.audit_events e JOIN app.organizations o ON o.id = e.organization_id WHERE o.slug = 'northstar' ORDER BY seq LIMIT 1 OFFSET 3").split("|")
    edit = "SET session_replication_role = replica; UPDATE audit.audit_events SET actor = '{}' WHERE seq = {} AND organization_id = (SELECT id FROM app.organizations WHERE slug = 'northstar');"
    sql(edit.format("someone-else", row[0]))
    second = people(verify)
    sql(edit.format(row[1], row[0]))
    third = people(verify)
    ok = [str(x.get("intact")) for x in (first, second, third)]
    expect("A changed audit record is found, and only that one", ok == ["True", "False", "True"] and str(second.get("first_broken")) == row[0], {"before": first, "changed": second, "restored": third})


DRILLS = {"worker": worker, "opa": opa, "tamper": tamper, "expired": expired, "audit": audit}

if __name__ == "__main__":
    for chosen in sys.argv[1:] or DRILLS:
        DRILLS[chosen]()
    sys.exit(failed > 0)
