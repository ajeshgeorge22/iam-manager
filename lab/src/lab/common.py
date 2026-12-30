"""Helpers shared by the lab services. All people, stores and companies are invented."""

import base64
import hashlib
import hmac
import json
import os
from typing import Any

import httpx
from fastapi import HTTPException, Request

REALM_PUBLIC = "http://localhost:8080/realms/northstar-stores"
REALM = "http://keycloak:8080/realms/northstar-stores"
SVID_SOCKET = "unix:///run/spire/workload/agent.sock"
VAULT = "http://vault:8200"
INVENTORY = "http://inventory-api:8000"
STORES = {"0412": "west", "0413": "west", "0977": "east"}


def signature(message: bytes) -> str:
    return hmac.new(os.environ["LAB_KEY"].encode(), message, hashlib.sha256).hexdigest()


async def signed(request: Request) -> None:
    """Only the platform API and the lab runner know this key."""
    if not hmac.compare_digest(request.headers.get("X-Signature", ""), signature(request.url.path.encode() + await request.body())):
        raise HTTPException(403, "signature required")


def call_signed(url: str, body: dict[str, Any] | None = None) -> httpx.Response:
    raw = json.dumps(body or {}).encode()
    return httpx.post(url, content=raw, headers={"Content-Type": "application/json", "X-Signature": signature(httpx.URL(url).path.encode() + raw)}, timeout=30)


def claims(token: str) -> dict[str, Any]:
    """Read a token without checking it. For showing evidence only, never for a decision."""
    part = token.split(".")[1]
    return dict(json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))))


def jwt_svid(audience: str) -> str:
    """Ask SPIRE who this container is. There is no secret here: SPIRE looks at the calling process."""
    from spiffe import WorkloadApiClient

    with WorkloadApiClient(socket_path=SVID_SOCKET, default_timeout=5) as client:
        return str(client.fetch_jwt_svid(audience={audience}).token)


def vault_login(role: str) -> httpx.Client:
    reply = httpx.post(f"{VAULT}/v1/auth/spire/login", json={"role": role, "jwt": jwt_svid("vault")}, timeout=10)
    reply.raise_for_status()
    return httpx.Client(base_url=VAULT, headers={"X-Vault-Token": reply.json()["auth"]["client_token"]}, timeout=10)
