"""Runs the demonstrations against the running lab and records what really happened, including anything unexpected."""

import json
import os
import sys
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import psycopg
from fastapi import Depends, FastAPI, HTTPException

from lab.common import INVENTORY, call_signed, signed
from lab.passkey import Browser, Passkey, Refused, refresh

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
AGENT, STRANGER, LIFECYCLE = "http://replenishment-agent:8000", "http://unregistered-agent:8000", "http://lifecycle:8000"
one_at_a_time = threading.Lock()


def connect() -> psycopg.Connection[Any]:
    db = psycopg.connect(os.environ["IAM_DATABASE_URL"], autocommit=True)
    db.execute("SELECT set_config('app.organization_id', (SELECT id::text FROM app.organizations WHERE slug = 'northstar'), false)")
    return db


class Run:
    """Collects results. A check passes only if reality matched the expectation."""

    def __init__(self, suite: str, integration: str = "live") -> None:
        self.suite, self.integration, self.id = suite, integration, str(uuid.uuid4())
        self.rows: list[dict[str, Any]] = []

    def check(self, name: str, expected: bool, detail: str, evidence: Any, started: float | None = None) -> None:
        took = round((time.perf_counter() - started) * 1000) if started else 0
        self.rows.append({"name": name, "status": "passed" if expected else "failed", "detail": detail[:300], "evidence": evidence, "duration_ms": took})

    def save(self) -> list[dict[str, Any]]:
        with connect() as db, db.transaction():
            for row in self.rows:
                db.execute("INSERT INTO app.evaluation_results (id, organization_id, suite, run_id, name, status, integration, detail, evidence, duration_ms) "
                           "VALUES (gen_random_uuid(), current_setting('app.organization_id')::uuid, %s, %s, %s, %s, %s, %s, %s, %s)",
                           (self.suite, self.id, row["name"], row["status"], self.integration, row["detail"], json.dumps(row["evidence"]), row["duration_ms"]))
        return self.rows


def hr(kind: str, person: str, path: str = "/events", **more: Any) -> httpx.Response:
    return call_signed(f"{LIFECYCLE}{path}", {"kind": kind, "person": person, **more})


def must(reply: httpx.Response) -> dict[str, Any]:
    if reply.is_error:
        raise RuntimeError(f"lab preparation failed: {reply.status_code} {reply.text[:200]}")
    return dict(reply.json())


class Colleague:
    """An invented person with a real account and a passkey, removed again when the demonstration ends."""

    def __init__(self, name: str, jobs: list[str], store: str = "0412", company: str = "northstar") -> None:
        self.name, self.passkey = f"{name}-{secrets_suffix()}", Passkey()
        account = must(hr("joiner", self.name, jobs=jobs, store=store, company=company))
        self.account = {k: v for k, v in account.items() if k != "first_password"}
        self.weak = Browser().enrol(self.name, account["first_password"], self.passkey)
        self.tokens = Browser().sign_in(self.passkey)

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> httpx.Response:
        return api(method, path, self.tokens["access_token"], body)

    def remove(self) -> None:
        hr("remove", self.name)


def secrets_suffix() -> str:
    return uuid.uuid4().hex[:5]


def api(method: str, path: str, token: str, body: dict[str, Any] | None = None) -> httpx.Response:
    return httpx.request(method, f"{INVENTORY}{path}", json=body, headers={"Authorization": f"Bearer {token}"} if token else {}, timeout=15)


def shown(reply: httpx.Response) -> dict[str, Any]:
    return {"status": reply.status_code, "answer": reply.json(), **({"www_authenticate": reply.headers["www-authenticate"]} if "www-authenticate" in reply.headers else {})}


def authorization(run: Run) -> None:
    people: list[Colleague] = []

    def person(*args: Any, **more: Any) -> Colleague:
        people.append(Colleague(*args, **more))
        return people[-1]

    def expect(name: str, status: int, method: str, path: str, token: str, body: dict[str, Any] | None = None, because: str = "") -> httpx.Response:
        started = time.perf_counter()
        reply = api(method, path, token, body)
        said = reply.json().get("detail", "") if reply.is_error else "allowed"
        run.check(name, reply.status_code == status and because in str(said), f"{reply.status_code}: {said}", {"request": f"{method} {path}", "expected_status": status, **shown(reply)}, started)
        return reply

    try:
        associate, manager, approver = person("ana", ["associate"]), person("marco", ["manager"]), person("fay", ["finance approver"])
        outsider = person("olu", ["associate"], company="contoso")
        order = {"store": "0412", "sku": "KTL-220", "quantity": 24}
        expect("Associate reads own store", 200, "GET", "/inventory/0412", associate.tokens["access_token"])
        expect("Associate reads another store", 403, "GET", "/inventory/0413", associate.tokens["access_token"])
        expect("Manager reads another store in the same region", 200, "GET", "/inventory/0413", manager.tokens["access_token"])
        expect("Manager reads a store in another region", 403, "GET", "/inventory/0977", manager.tokens["access_token"])
        expect("Associate creates an order", 403, "POST", "/orders", associate.tokens["access_token"], order)
        created = expect("Manager creates an order", 201, "POST", "/orders", manager.tokens["access_token"], order)
        number = created.json().get("id", 0)
        must(hr("mover", manager.name, jobs=["finance approver"], store="0412"))
        manager.tokens = Browser().sign_in(manager.passkey)
        expect("The same person changes job and approves their own order", 403, "POST", f"/orders/{number}/approve", manager.tokens["access_token"], because="you created this order")
        expect("A different approver approves it", 200, "POST", f"/orders/{number}/approve", approver.tokens["access_token"])
        expect("User of another company", 403, "GET", "/inventory/0412", outsider.tokens["access_token"], because="different tenant")
        expect("Token from a password sign-in", 401, "GET", "/inventory/0412", associate.weak["access_token"], because="passkey")
        head, payload, sign = associate.tokens["access_token"].split(".")
        expect("Token with a changed signature", 401, "GET", "/inventory/0412", f"{head}.{payload}.{sign[:-6]}AAAAAA")
        expect("Identity token used as an access token", 401, "GET", "/inventory/0412", associate.tokens["id_token"])
        expect("No token", 401, "GET", "/inventory/0412", "")
    finally:
        for p in people:
            p.remove()


def agent(run: Run) -> None:
    def step(name: str, title: str, good: Callable[[dict[str, Any]], bool], say: Callable[[dict[str, Any]], str], host: str = AGENT) -> dict[str, Any]:
        started = time.perf_counter()
        reply = httpx.post(f"{host}/steps/{name}", timeout=30)
        reply.raise_for_status()
        result = dict(reply.json())
        run.check(title, good(result), say(result), result, started)
        return result

    def switch(status: str) -> None:
        with connect() as db, db.transaction():
            if db.execute("UPDATE app.registered_agents SET status = %s, updated_at = now() WHERE name = 'replenishment' AND status IN ('active', 'suspended')", (status,)).rowcount != 1:
                raise RuntimeError("the replenishment agent is not active in the registry, so this demonstration cannot run")
            db.execute("INSERT INTO audit.audit_events (organization_id, actor_kind, actor, action, target_kind, target_id, decision, details) "
                       "VALUES (current_setting('app.organization_id')::uuid, 'system', 'identity-lab', %s, 'agent', 'replenishment', 'done', '{}')", (f"registry.{'suspend' if status == 'suspended' else 'restore'}",))

    refusal = lambda r: f"{r.get('status', '')} {r.get('refusal') or r.get('answer', {}).get('detail', '')}".strip()  # noqa: E731
    switch("active")
    step("identity", "SPIRE recognises the agent's container", lambda r: r["ok"] and r["identity"].endswith("/agent/replenishment"), lambda r: f"{r.get('identity', r.get('refusal'))}, valid {r.get('lifetime_seconds')} seconds")
    step("identity", "The same image in an unregistered container gets no identity", lambda r: not r["ok"], lambda r: r.get("refusal", "an identity was issued"), STRANGER)
    step("token", "Keycloak accepts that identity instead of a client secret", lambda r: r["ok"] and r["audience"] == "inventory-api", lambda r: f"Token for {r.get('audience', refusal(r))}, no stored secret")
    step("read-own-store", "Agent reads a store in its scope", lambda r: r["status"] == 200, lambda r: f"{r['status']}: {len(r['answer'].get('items', []))} items")
    step("read-other-store", "Agent reads a store outside its scope", lambda r: r["status"] == 403, refusal)
    step("create-order", "Agent tries an action it was not given", lambda r: r["status"] == 403, refusal)
    step("certificate", "Vault issues a certificate for ten minutes", lambda r: r["ok"] and r["valid_minutes"] <= 11, lambda r: f"{', '.join(r.get('names', []))}, {r.get('valid_minutes')} minutes")
    step("database-password", "Vault refuses the agent a database login", lambda r: r["status"] == 403, refusal)
    step("token-wrong-audience", "An identity made for Vault is refused by Keycloak", lambda r: not r["ok"], refusal)
    step("token", "Agent holds a fresh, valid token", lambda r: r["ok"], lambda r: f"Valid for {r.get('lifetime_seconds')} seconds")
    try:
        switch("suspended")
        step("read-own-store", "After suspension the same valid token is refused at once", lambda r: r["status"] == 403 and "not active" in str(r["answer"]), refusal)
    finally:
        switch("active")
    step("read-own-store", "After it is restored the agent works again", lambda r: r["status"] == 200, lambda r: str(r["status"]))
    started = time.perf_counter()
    health = httpx.get(f"{INVENTORY}/health", timeout=15)
    run.check("The API's own database login is temporary", health.is_success and health.json()["database_login"].startswith("v-"), f"{health.json().get('database_login')}, renewed within {health.json().get('lease_seconds')} seconds", health.json(), started)


def lifecycle(run: Run) -> None:
    started = time.perf_counter()
    person = Colleague("jo", ["associate"], store="0412")
    ghost = f"ghost-{secrets_suffix()}"
    try:
        first = person.call("GET", "/inventory/0412")
        run.check("Joiner gets an account, a group and a passkey", first.status_code == 200, f"Reads store 0412: {first.status_code}", {"account": person.account, **shown(first)}, started)

        started, old = time.perf_counter(), person.tokens
        moved = must(hr("mover", person.name, jobs=["manager"], store="0977"))
        again = refresh(old)
        run.check("Mover's old session ends", again.status_code == 400, f"{again.status_code}: {again.json().get('error_description')}", {"account": moved, "refresh": again.json()}, started)
        person.tokens = Browser().sign_in(person.passkey)
        new, before = person.call("GET", "/inventory/0977"), person.call("GET", "/inventory/0412")
        run.check("Mover has the new access and not the old", (new.status_code, before.status_code) == (200, 403), f"New store {new.status_code}, old store {before.status_code}", {"new_store": shown(new), "old_store": shown(before)})

        both = hr("joiner", f"sod-{secrets_suffix()}", jobs=["manager", "finance approver"])
        run.check("Two conflicting jobs are refused before an account exists", both.status_code == 409, f"{both.status_code}: {both.json().get('detail')}", shown(both))

        started, last = time.perf_counter(), person.tokens
        gone = must(hr("leaver", person.name))
        run.check("Leaver's account is disabled and empty", gone["active"] is False and not gone["groups"], "Disabled, no groups", gone, started)
        try:
            Browser().sign_in(person.passkey)
            outcome = "signed in"
        except Refused as error:
            outcome = str(error)
        run.check("Leaver cannot sign in with their passkey", outcome != "signed in", outcome, {"keycloak_said": outcome})
        renewed = refresh(last)
        run.check("Leaver's session cannot be renewed", renewed.status_code == 400, f"{renewed.status_code}: {renewed.json().get('error_description')}. An access token already issued ends within five minutes.", renewed.json())

        must(hr("joiner", ghost, path="/unmanaged"))
        found = must(call_signed(f"{LIFECYCLE}/reconcile"))
        run.check("An account that HR does not know is found and disabled", ghost in found["disabled_without_hr_record"], ", ".join(found["disabled_without_hr_record"]) or "none found", found)
    finally:
        person.remove()
        hr("remove", ghost)


DEMOS: dict[str, tuple[str, str, Callable[[Run], None]]] = {
    "authorization": ("Demo B", "live", authorization), "agent": ("Demo C", "live", agent), "lifecycle": ("Lifecycle", "live, with a simulated HR system", lifecycle)}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/status")
def status() -> dict[str, bool]:
    def up(url: str, method: str = "GET", good: Callable[[httpx.Response], bool] = lambda r: r.is_success) -> bool:
        try:
            return good(httpx.request(method, url, timeout=3))
        except (httpx.HTTPError, ValueError, KeyError):
            return False

    return {"spire": up(f"{AGENT}/steps/identity", "POST", lambda r: r.json()["ok"]), "vault": up("http://vault:8200/v1/sys/health"),
            "inventory": up(f"{INVENTORY}/health"), "lifecycle": up(f"{LIFECYCLE}/health")}


@app.post("/demos/{demo}", dependencies=[Depends(signed)])
def run_demo(demo: str) -> dict[str, Any]:
    if demo not in DEMOS:
        raise HTTPException(404, "unknown demonstration")
    if not one_at_a_time.acquire(blocking=False):
        raise HTTPException(409, "a demonstration is already running")
    try:
        suite, integration, steps = DEMOS[demo]
        run = Run(suite, integration)
        try:
            steps(run)
        except (RuntimeError, Refused, httpx.HTTPError, psycopg.Error, KeyError, ValueError) as error:
            run.check("The demonstration stopped early", False, f"{type(error).__name__}: {error}", {})
        return {"suite": suite, "run_id": run.id, "results": run.save()}
    finally:
        one_at_a_time.release()


def record() -> None:
    """Store results of a test that ran in a real browser outside this container: python -m lab.runner SUITE < results.json"""
    run = Run(sys.argv[1])
    for row in json.load(sys.stdin):
        run.check(row["name"], row["passed"], row["detail"], row.get("evidence", {}))
    print(f"recorded {len(run.save())} results for {run.suite}")


if __name__ == "__main__":
    record()
