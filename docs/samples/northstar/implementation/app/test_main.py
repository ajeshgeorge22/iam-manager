import time

import jwt
import main
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

KEY = ec.generate_private_key(ec.SECP256R1())
CLAIMS = {"iss": "https://idp.test", "aud": "inventory-api", "sub": "u1", "tenant": "northstar", "roles": ["store_associate"], "store": "0412"}


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setenv("OIDC_ISSUER", "https://idp.test")
    monkeypatch.setenv("OIDC_AUDIENCE", "inventory-api")
    monkeypatch.setenv("OPA_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(main, "signing_key", lambda token: KEY.public_key())


def call(allow=None, monkeypatch=None, key=KEY, **changes):
    if allow is not None:
        monkeypatch.setattr(main, "ask_policy", lambda document: allow)
    token = jwt.encode({**CLAIMS, "exp": time.time() + 60, **changes}, key, algorithm="ES256")
    return TestClient(main.app).get("/stores/0412/inventory", headers={"Authorization": f"Bearer {token}"}).status_code


def test_allowed(monkeypatch):
    assert call(True, monkeypatch) == 200


def test_policy_denies(monkeypatch):
    assert call(False, monkeypatch) == 403


def test_policy_unreachable_is_denied():
    assert call() == 403


def test_missing_token():
    assert TestClient(main.app).get("/stores/0412/inventory").status_code == 401


@pytest.mark.parametrize("bad", [{"aud": "other"}, {"iss": "https://evil.test"}, {"exp": 1}])
def test_bad_claims(monkeypatch, bad):
    assert call(True, monkeypatch, **bad) == 401


def test_wrong_signature(monkeypatch):
    assert call(True, monkeypatch, key=ec.generate_private_key(ec.SECP256R1())) == 401
