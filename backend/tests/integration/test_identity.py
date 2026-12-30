"""Token checks on the real API with real Keycloak tokens."""

import asyncio
import base64
import json
import os
import time
import uuid

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import text

from iam_architect.api import auth
from iam_architect.db import session
from tests.platform_client import API, login


def status(token):
    return httpx.get(f"{API}/api/v1/me", headers={"Authorization": f"Bearer {token}"} if token else {}).status_code


def test_valid_token(maya):
    assert status(maya.token) == 200


def test_no_token_and_wrong_scheme():
    assert status(None) == 401
    assert httpx.get(f"{API}/api/v1/me", headers={"Authorization": "Basic abc"}).status_code == 401


def test_changed_claims_are_refused(maya):
    head, body, signature = maya.token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(body + "=="))
    claims["realm_access"]["roles"] = ["security_reviewer", "platform_admin"]
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    assert status(f"{head}.{forged}.{signature}") == 401


@pytest.mark.parametrize("change", [{"aud": "another-api"}, {"iss": "http://localhost:8080/realms/other"}, {"exp": 1}, {}])
def test_token_signed_by_someone_else_is_refused(maya, change):
    claims = jwt.decode(maya.token, options={"verify_signature": False}) | {"exp": time.time() + 60} | change
    kid = jwt.get_unverified_header(maya.token)["kid"]
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert status(jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})) == 401


def test_unsigned_token_is_refused(maya):
    claims = jwt.decode(maya.token, options={"verify_signature": False})
    assert status(jwt.encode(claims, None, algorithm="none")) == 401


def test_id_token_is_not_an_access_token():
    tokens = login("maya")
    assert status(tokens["id_token"]) == 401


def test_lab_realm_token_is_refused():
    """A genuine Keycloak token from another realm and for another audience."""
    reply = httpx.post("http://keycloak:8080/realms/northstar-stores/protocol/openid-connect/token",
                       data={"grant_type": "client_credentials", "client_id": "lifecycle-service", "client_secret": os.environ["LIFECYCLE_CLIENT_SECRET"]})
    assert reply.status_code == 200
    assert status(reply.json()["access_token"]) == 401


def test_password_grant_is_disabled():
    reply = httpx.post("http://keycloak:8080/realms/northstar/protocol/openid-connect/token",
                       data={"grant_type": "password", "client_id": "iam-architect-web", "client_secret": os.environ["WEB_CLIENT_SECRET"], "username": "maya", "password": os.environ["DEMO_PASSWORD"]})
    assert reply.status_code == 400 and reply.json()["error"] == "unauthorized_client"


async def test_first_sign_in_with_parallel_calls():
    """A page sends several calls at once. The person must be created once, and no call may fail."""
    claims = {"sub": f"test-{uuid.uuid4()}", "org": "northstar", "preferred_username": "first-visit", "realm_access": {"roles": ["architect", "auditor"]}}
    try:
        people = await asyncio.gather(*(auth._store(claims) for _ in range(8)))
        assert len({p.id for p in people}) == 1
        async with session.tenant_session(people[0].organization_id) as s:
            stored = await s.scalars(text("SELECT role FROM app.user_roles WHERE user_id = :u ORDER BY role"), {"u": people[0].id})
            assert list(stored) == ["architect", "auditor"]
            await s.execute(text("DELETE FROM app.user_roles WHERE user_id = :u"), {"u": people[0].id})
            await s.execute(text("DELETE FROM app.users WHERE id = :u"), {"u": people[0].id})
    finally:
        await session.engine().dispose()
