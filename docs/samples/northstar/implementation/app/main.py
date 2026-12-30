"""Reference resource server: validates the token, then asks OPA. Denies on any doubt."""

import os
from typing import Any

import httpx
import jwt
from fastapi import Depends, FastAPI, Header, HTTPException

app = FastAPI(title="Reference inventory API")


def signing_key(token: str) -> Any:
    return jwt.PyJWKClient(os.environ["OIDC_JWKS_URL"]).get_signing_key_from_jwt(token).key


def subject(authorization: str = Header(default="")) -> dict[str, Any]:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "missing token")
    try:
        return jwt.decode(token, signing_key(token), algorithms=["RS256", "ES256"], issuer=os.environ["OIDC_ISSUER"],
                          audience=os.environ["OIDC_AUDIENCE"], options={"require": ["exp", "iss", "aud", "sub"]})
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "invalid token") from exc


def ask_policy(document: dict[str, Any]) -> bool:
    try:
        reply = httpx.post(f"{os.environ['OPA_URL']}/v1/data/retail/authz/decision", json={"input": document}, timeout=2)
        reply.raise_for_status()
        return reply.json()["result"]["allow"] is True
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return False


@app.get("/stores/{store}/inventory")
def inventory(store: str, claims: dict[str, Any] = Depends(subject)) -> dict[str, Any]:
    document = {
        "subject": {"type": "user", "id": claims["sub"], "tenant": claims.get("tenant"), "roles": claims.get("roles", []),
                    "store": claims.get("store"), "region": claims.get("region")},
        "action": "inventory.read",
        "resource": {"type": "inventory", "tenant": claims.get("tenant"), "store": store, "region": claims.get("region")},
        "context": {},
    }
    if not ask_policy(document):
        raise HTTPException(403, "not permitted")
    return {"store": store, "items": []}
