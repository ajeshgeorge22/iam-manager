"""Turns HR events into accounts. The HR system is simulated in memory. The accounts are real Keycloak accounts, changed through SCIM 2.0."""

import os
import secrets
from typing import Any, Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from lab.common import REALM, STORES, signed

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
ADMIN = "http://keycloak:8080/admin/realms/northstar-stores"
USER, WORK = "urn:ietf:params:scim:schemas:core:2.0:User", "urn:ietf:params:scim:schemas:extension:enterprise:2.0:User"
PATCH = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
GROUPS = {"associate": "store-associates", "manager": "store-managers", "finance approver": "finance-approvers"}
CONFLICTS = [{"manager", "finance approver"}]
SAMPLE = {"alex", "morgan", "priya", "sasha"}
hr: dict[str, dict[str, Any]] = {}


class Event(BaseModel):
    kind: Literal["joiner", "mover", "leaver", "remove"]
    person: str = Field(pattern=r"^[a-z][a-z0-9-]{2,30}$")
    jobs: list[str] = Field(default=[], max_length=3)
    store: str = "0412"
    company: Literal["northstar", "contoso"] = "northstar"


def keycloak(scope: str = "") -> httpx.Client:
    """Two narrow tokens: one that SCIM accepts, and one for the few things SCIM does not cover."""
    form = {"grant_type": "client_credentials", "client_id": "lifecycle-service", "client_secret": os.environ["LIFECYCLE_CLIENT_SECRET"]} | ({"scope": scope} if scope else {})
    reply = httpx.post(f"{REALM}/protocol/openid-connect/token", data=form, timeout=10)
    reply.raise_for_status()
    return httpx.Client(headers={"Authorization": f"Bearer {reply.json()['access_token']}"}, timeout=15)


def scim(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    with keycloak() as http:
        reply = http.request(method, f"{REALM}/scim/v2{path}", json=body, headers={"Content-Type": "application/scim+json"})
    if reply.is_error:
        raise HTTPException(502, f"SCIM {method} {path.split('?')[0]} answered {reply.status_code}: {reply.text[:200]}")
    return reply.json() if reply.content else None


def find(person: str) -> dict[str, Any] | None:
    found = scim("GET", f'/Users?filter=userName eq "{person}"').get("Resources", [])
    return found[0] if found else None


def group_ids() -> dict[str, str]:
    return {g["displayName"]: g["id"] for g in scim("GET", "/Groups?count=50")["Resources"]}


def membership(user_id: str, op: Literal["add", "remove"], jobs: list[str]) -> None:
    ids = group_ids()
    for job in jobs:
        change = {"op": op, "path": "members", "value": [{"value": user_id}]} if op == "add" else {"op": op, "path": f'members[value eq "{user_id}"]'}
        scim("PATCH", f"/Groups/{ids[GROUPS[job]]}", {"schemas": [PATCH], "Operations": [change]})


def end_sessions(user_id: str) -> None:
    with keycloak("kc-admin-api") as admin:
        admin.post(f"{ADMIN}/users/{user_id}/logout").raise_for_status()


def first_sign_in(user_id: str) -> str:
    """A one-time password that is only accepted by the page where a passkey is created."""
    password = secrets.token_urlsafe(16) + "aA1!"
    with keycloak("kc-admin-api") as admin:
        admin.put(f"{ADMIN}/users/{user_id}/reset-password", json={"type": "password", "value": password, "temporary": False}).raise_for_status()
        user = admin.get(f"{ADMIN}/users/{user_id}").json()
        admin.put(f"{ADMIN}/users/{user_id}", json=user | {"requiredActions": ["webauthn-register-passwordless"]}).raise_for_status()
    return password


@app.get("/health")
def health() -> dict[str, str]:
    scim("GET", "/Users?count=1")
    return {"status": "ok"}


@app.post("/events", dependencies=[Depends(signed)])
def event(e: Event) -> dict[str, Any]:
    if unknown := set(e.jobs) - set(GROUPS):
        raise HTTPException(422, f"unknown job: {', '.join(unknown)}")
    if any(pair <= set(e.jobs) for pair in CONFLICTS):
        raise HTTPException(409, "separation of duties: one person may not create and approve orders")
    if e.store not in STORES:
        raise HTTPException(422, "unknown store")
    work = {"department": e.store, "division": STORES[e.store], "organization": e.company}
    user = find(e.person)

    if e.kind == "joiner":
        if user:
            raise HTTPException(409, "this account already exists")
        first, _, last = e.person.partition("-")
        user = scim("POST", "/Users", {"schemas": [USER, WORK], "userName": e.person, "active": True, "name": {"givenName": first.title(), "familyName": (last or "Sample").title()},
                                       "emails": [{"value": f"{e.person}@northstar.example", "primary": True}], WORK: work})
        membership(user["id"], "add", e.jobs)
        hr[e.person] = {"jobs": e.jobs, "store": e.store}
        return {"id": user["id"], "scim": user[WORK], "groups": [GROUPS[j] for j in e.jobs], "first_password": first_sign_in(user["id"])}
    if user is None:
        raise HTTPException(404, "no such account")
    old = hr.get(e.person, {}).get("jobs", [])
    if e.kind == "remove":
        scim("DELETE", f"/Users/{user['id']}")
        hr.pop(e.person, None)
        return {"removed": e.person}
    # Old access goes first, so that a failure in the middle leaves too little access rather than too much.
    membership(user["id"], "remove", old)
    if e.kind == "leaver":
        scim("PATCH", f"/Users/{user['id']}", {"schemas": [PATCH], "Operations": [{"op": "replace", "path": "active", "value": False}]})
        hr.pop(e.person, None)
    else:
        scim("PUT", f"/Users/{user['id']}", {**{k: v for k, v in user.items() if k not in ("meta", "groups")}, WORK: work})
        membership(user["id"], "add", e.jobs)
        hr[e.person] = {"jobs": e.jobs, "store": e.store}
    end_sessions(user["id"])
    now = scim("GET", f"/Users/{user['id']}")
    return {"id": user["id"], "active": now["active"], "scim": now.get(WORK, {}), "groups": [GROUPS[j] for j in hr.get(e.person, {}).get("jobs", [])]}


@app.post("/unmanaged", dependencies=[Depends(signed)])
def unmanaged(e: Event) -> dict[str, str]:
    """For the demonstration: an administrator creates an account and tells nobody."""
    return {"id": scim("POST", "/Users", {"schemas": [USER], "userName": e.person, "active": True})["id"]}


@app.post("/reconcile", dependencies=[Depends(signed)])
def reconcile() -> dict[str, Any]:
    """Compare Keycloak with HR. An active account without a person behind it is switched off."""
    orphans = []
    for user in scim("GET", "/Users?count=100")["Resources"]:
        if user.get("active") and user["userName"] not in hr.keys() | SAMPLE:
            scim("PATCH", f"/Users/{user['id']}", {"schemas": [PATCH], "Operations": [{"op": "replace", "path": "active", "value": False}]})
            orphans.append(user["userName"])
    return {"disabled_without_hr_record": orphans, "known_to_hr": sorted(hr)}
