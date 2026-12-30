"""Replenishment agent. It holds no secret of any kind: every credential starts from what SPIRE says about this container.

The same image also runs as "unregistered-agent", which SPIRE does not know. Each step takes no input from the caller.
"""

from typing import Any

import httpx
from cryptography import x509
from fastapi import FastAPI

from lab.common import INVENTORY, REALM, REALM_PUBLIC, claims, jwt_svid, vault_login

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
IDENTITY = "spiffe://northstar.example/agent/replenishment"
held: dict[str, str] = {}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/steps/identity")
def identity() -> dict[str, Any]:
    try:
        c = claims(jwt_svid("vault"))
    except Exception as error:  # the library raises several unrelated types
        return {"ok": False, "refusal": f"{type(error).__name__}: {error}"[:300]}
    return {"ok": True, "identity": c["sub"], "audience": c["aud"], "lifetime_seconds": c["exp"] - c["iat"]}


@app.post("/steps/token")
def token() -> dict[str, Any]:
    """The signed identity replaces a client secret (RFC 7523)."""
    return ask_keycloak(REALM_PUBLIC)


@app.post("/steps/token-wrong-audience")
def wrong_audience() -> dict[str, Any]:
    return ask_keycloak("vault")


def ask_keycloak(audience: str) -> dict[str, Any]:
    reply = httpx.post(f"{REALM}/protocol/openid-connect/token", timeout=10, data={
        "grant_type": "client_credentials", "client_assertion": jwt_svid(audience)}
        | {"client_id": "replenishment-agent", "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"})
    if reply.status_code != 200:
        return {"ok": False, "status": reply.status_code, "refusal": reply.json().get("error_description", reply.text[:200])}
    held["token"] = reply.json()["access_token"]
    c = claims(held["token"])
    return {"ok": True, "client": c["azp"], "audience": c["aud"], "lifetime_seconds": c["exp"] - c["iat"], "stored_secret_used": False}


def call(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    reply = httpx.request(method, f"{INVENTORY}{path}", json=body, headers={"Authorization": f"Bearer {held.get('token', '')}"}, timeout=15)
    return {"ok": reply.is_success, "status": reply.status_code, "request": f"{method} {path}", "answer": reply.json()}


@app.post("/steps/read-own-store")
def own_store() -> dict[str, Any]:
    return call("GET", "/inventory/0412")


@app.post("/steps/read-other-store")
def other_store() -> dict[str, Any]:
    return call("GET", "/inventory/0977")


@app.post("/steps/create-order")
def order() -> dict[str, Any]:
    return call("POST", "/orders", {"store": "0412", "sku": "KTL-220", "quantity": 24})


@app.post("/steps/certificate")
def certificate() -> dict[str, Any]:
    with vault_login("replenishment") as vault:
        reply = vault.post("/v1/pki/issue/agent", json={"uri_sans": IDENTITY})
    if reply.status_code != 200:
        return {"ok": False, "status": reply.status_code, "refusal": reply.text[:200]}
    cert = x509.load_pem_x509_certificate(reply.json()["data"]["certificate"].encode())
    names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.UniformResourceIdentifier)
    return {"ok": True, "names": names, "serial": format(cert.serial_number, "x"), "valid_minutes": round((cert.not_valid_after_utc - cert.not_valid_before_utc).total_seconds() / 60)}


@app.post("/steps/database-password")
def database_password() -> dict[str, Any]:
    """Ask for something this agent has no reason to have."""
    with vault_login("replenishment") as vault:
        reply = vault.get("/v1/database/creds/inventory")
    return {"ok": reply.is_success, "status": reply.status_code, "refusal": "; ".join(reply.json().get("errors", []))[:200] if not reply.is_success else ""}
