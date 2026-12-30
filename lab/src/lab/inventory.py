"""Inventory API: a resource server that checks the token, asks OPA about every request and refuses when it cannot ask.

It stores no password. Its database login comes from Vault, which trusts its SPIRE identity.
"""

import logging
import threading
import time
from typing import Annotated, Any

import httpx
import jwt
import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from lab.common import REALM, REALM_PUBLIC, STORES, vault_login

log = logging.getLogger("inventory")
logging.basicConfig(level=logging.INFO, format="%(message)s")
app = FastAPI(title="Northstar inventory API", docs_url=None, redoc_url=None, openapi_url=None)
keys = jwt.PyJWKClient(f"{REALM}/protocol/openid-connect/certs", cache_keys=True, lifespan=300)
AGENTS = {"replenishment-agent": "spiffe://northstar.example/agent/replenishment"}


class Database:
    """Short-lived credentials, replaced when half their life is over."""

    def __init__(self) -> None:
        self.username, self.password, self.renew_at, self.lease_seconds = "", "", 0.0, 0
        self.lock = threading.Lock()

    def connect(self, name: str) -> psycopg.Connection[Any]:
        with self.lock:
            if time.time() > self.renew_at:
                with vault_login("inventory-api") as vault:
                    reply = vault.get("/v1/database/creds/inventory")
                reply.raise_for_status()
                lease = reply.json()
                self.username, self.password, self.lease_seconds = lease["data"]["username"], lease["data"]["password"], lease["lease_duration"]
                self.renew_at = time.time() + self.lease_seconds / 2
        return psycopg.connect(host="postgres", dbname=name, user=self.username, password=self.password, connect_timeout=5, autocommit=True)


database = Database()


def registration(spiffe_id: str) -> dict[str, Any]:
    """Read the agent's current registration. Read on every request, so that suspension works at once."""
    with database.connect("iam") as db:
        db.execute("SELECT set_config('app.organization_id', (SELECT id::text FROM app.organizations WHERE slug = 'northstar'), false)")
        row = db.execute("SELECT status, scopes, expires_at FROM app.registered_agents WHERE spiffe_id = %s", (spiffe_id,)).fetchone()
    return {"spiffe_id": spiffe_id, "status": row[0], "scopes": row[1], "expires_at": row[2].isoformat()} if row else {"status": "unknown", "scopes": [], "expires_at": "2000-01-01T00:00:00Z"}


def caller(authorization: Annotated[str, Header()] = "") -> dict[str, Any]:
    """Who is asking, according to a verified token."""
    kind, _, token = authorization.partition(" ")
    if kind.lower() != "bearer" or not token:
        raise HTTPException(401, "a bearer token is required", {"WWW-Authenticate": "Bearer"})
    try:
        c = jwt.decode(token, keys.get_signing_key_from_jwt(token).key, algorithms=["RS256"], audience="inventory-api", issuer=REALM_PUBLIC, options={"require": ["exp", "iss", "aud", "sub", "azp"]})
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "signing keys are not available") from None
    except jwt.PyJWTError as error:
        raise HTTPException(401, f"token refused: {type(error).__name__}", {"WWW-Authenticate": 'Bearer error="invalid_token"'}) from None
    if c["azp"] in AGENTS:
        return {"type": "agent", "id": AGENTS[c["azp"]], "tenant": c.get("tenant"), "roles": []}
    if c.get("acr") != "phishing_resistant":
        # RFC 9470: say which sign-in would be good enough.
        raise HTTPException(401, "sign in with a passkey", {"WWW-Authenticate": 'Bearer error="insufficient_user_authentication", acr_values="phishing_resistant"'})
    return {"type": "user", "id": c["sub"], "tenant": c.get("tenant"), "roles": c.get("realm_access", {}).get("roles", []), "store": c.get("store"), "region": c.get("region"), "assurance": "AAL2"}


Caller = Annotated[dict[str, Any], Depends(caller)]


def allow(subject: dict[str, Any], action: str, resource: dict[str, Any]) -> None:
    question: dict[str, Any] = {"subject": subject, "action": action, "resource": {"tenant": "northstar", **resource}, "context": {"managed_device": False, "change_ticket": ""}}
    try:
        if subject["type"] == "agent":
            question["agent"] = registration(subject["id"])
        reply = httpx.post("http://opa:8181/v1/data/retail/authz/decision", json={"input": question}, timeout=3)
        reply.raise_for_status()
        decision = reply.json()["result"]
    except (httpx.HTTPError, psycopg.Error, KeyError, ValueError) as error:
        log.warning("no decision for %s: %s", action, type(error).__name__)
        raise HTTPException(503, "no authorization decision, so the request is refused") from None
    log.info("%s %s %s %s %s", "allow" if decision["allow"] else "deny", subject["type"], action, resource, decision["reasons"])
    if decision["allow"] is not True:
        raise HTTPException(403, "; ".join(decision["reasons"]))


def store_resource(kind: str, store: str) -> dict[str, Any]:
    if store not in STORES:
        raise HTTPException(404, "unknown store")
    return {"type": kind, "store": store, "region": STORES[store]}


@app.get("/health")
def health() -> dict[str, Any]:
    with database.connect("lab") as db:
        db.execute("SELECT 1 FROM stock LIMIT 1")
    return {"status": "ok", "database_login": database.username, "lease_seconds": database.lease_seconds}


@app.get("/inventory/{store}")
def read(store: str, who: Caller) -> dict[str, Any]:
    allow(who, "inventory.read", store_resource("inventory", store))
    with database.connect("lab") as db:
        rows = db.execute("SELECT sku, name, quantity FROM stock WHERE store = %s ORDER BY name", (store,)).fetchall()
    return {"store": store, "items": [{"sku": s, "name": n, "quantity": q} for s, n, q in rows]}


class NewOrder(BaseModel):
    store: str = Field(pattern=r"^\d{4}$")
    sku: str = Field(max_length=20)
    quantity: int = Field(ge=1, le=500)


@app.post("/orders", status_code=201)
def create(order: NewOrder, who: Caller) -> dict[str, Any]:
    allow(who, "order.create", store_resource("order", order.store))
    with database.connect("lab") as db:
        row = db.execute("INSERT INTO orders (store, sku, quantity, created_by) VALUES (%s, %s, %s, %s) RETURNING id", (order.store, order.sku, order.quantity, who["id"])).fetchone()
    return {"id": row[0] if row else None, "state": "waiting for approval"}


@app.post("/orders/{order_id}/approve")
def approve(order_id: int, who: Caller) -> dict[str, Any]:
    with database.connect("lab") as db:
        row = db.execute("SELECT store, created_by FROM orders WHERE id = %s", (order_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "unknown order")
        allow(who, "order.approve", store_resource("order", row[0]) | {"created_by": row[1]})
        done = db.execute("UPDATE orders SET approved_by = %s WHERE id = %s AND approved_by IS NULL", (who["id"], order_id))
    return {"id": order_id, "state": "approved" if done.rowcount else "already approved"}
