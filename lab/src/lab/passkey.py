"""A software passkey and just enough of a browser to use it with Keycloak's real pages.

It does what a security key does: create a key pair, then sign Keycloak's challenge. The private key stays in this process.
"""

import base64
import hashlib
import html
import json
import os
import re
import secrets
from typing import Any
from urllib.parse import parse_qs, urlsplit

import cbor2
import httpx
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from lab.common import REALM

PUBLIC, INSIDE = "http://localhost:8080", "http://keycloak:8080"
CALLBACK = "http://localhost:3001/callback"
USER_PRESENT, USER_VERIFIED, NEW_CREDENTIAL = 0x01, 0x04, 0x40


class Refused(Exception):
    pass


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class Passkey:
    def __init__(self) -> None:
        self.key, self.id, self.count, self.user = ec.generate_private_key(ec.SECP256R1()), secrets.token_bytes(32), 0, ""

    def _authenticator_data(self, flags: int) -> bytes:
        self.count += 1
        return hashlib.sha256(b"localhost").digest() + bytes([flags]) + self.count.to_bytes(4, "big")

    @staticmethod
    def _client_data(kind: str, challenge: str, origin: str) -> bytes:
        return json.dumps({"type": kind, "challenge": challenge, "origin": origin, "crossOrigin": False}).encode()

    def create(self, challenge: str, user: str) -> dict[str, str]:
        self.user = user
        point = self.key.public_key().public_numbers()
        public = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: point.x.to_bytes(32, "big"), -3: point.y.to_bytes(32, "big")})
        data = self._authenticator_data(USER_PRESENT | USER_VERIFIED | NEW_CREDENTIAL) + bytes(16) + len(self.id).to_bytes(2, "big") + self.id + public
        return {"clientDataJSON": b64(self._client_data("webauthn.create", challenge, PUBLIC)), "attestationObject": b64(cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data})),
                "publicKeyCredentialId": b64(self.id), "authenticatorLabel": "Lab software passkey", "transports": "internal", "error": ""}

    def sign(self, challenge: str, origin: str = PUBLIC) -> dict[str, str]:
        data, client = self._authenticator_data(USER_PRESENT | USER_VERIFIED), self._client_data("webauthn.get", challenge, origin)
        signature = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"clientDataJSON": b64(client), "authenticatorData": b64(data), "signature": b64(signature), "credentialId": b64(self.id), "userHandle": self.user, "error": ""}


class Browser:
    def __init__(self) -> None:
        self.http = httpx.Client(headers={"Host": "localhost:8080"}, timeout=20)
        self.verifier = secrets.token_urlsafe(48)

    def _send(self, method: str, url: str, **options: Any) -> httpx.Response:
        # Keycloak marks its cookies Secure and treats localhost as secure. This client does not, so it sends them by hand.
        cookies = "; ".join(f"{c.name}={c.value}" for c in self.http.cookies.jar)
        for _ in range(6):
            reply = self.http.request(method, url.replace(PUBLIC, INSIDE), headers={"Cookie": cookies} if cookies else {}, **options)
            target = reply.headers.get("location", "")
            if not target or target.startswith(CALLBACK):
                return reply
            method, url, options = "GET", target, {}
            cookies = "; ".join(f"{c.name}={c.value}" for c in self.http.cookies.jar)
        raise Refused("too many redirects")

    def open(self, client: str) -> httpx.Response:
        challenge = b64(hashlib.sha256(self.verifier.encode()).digest())
        query = httpx.QueryParams(client_id=client, redirect_uri=CALLBACK, response_type="code", scope="openid", state="lab", code_challenge=challenge, code_challenge_method="S256")
        return self._send("GET", f"{REALM}/protocol/openid-connect/auth?{query}")

    @staticmethod
    def _form(page: str) -> str:
        if not (found := re.search(r'<form[^>]*action="([^"]+)"', page)):
            raise Refused("Keycloak showed no form")
        return html.unescape(found[1])

    @staticmethod
    def _challenge(page: str) -> str:
        if not (found := re.search(r'challenge\s*:\s*"([^"]+)"', page)):
            raise Refused("Keycloak did not ask for a passkey")
        return found[1]

    def _tokens(self, client: str, reply: httpx.Response) -> dict[str, Any]:
        code = parse_qs(urlsplit(reply.headers.get("location", "")).query).get("code")
        if not code:
            title = re.search(r'class="[^"]*(?:alert__title|error-text|instruction|feedback-text)[^"]*"[^>]*>\s*([^<\s][^<]+)', reply.text)
            raise Refused(html.unescape(title[1]).strip() if title else "Keycloak did not complete the sign-in")
        answer = httpx.post(f"{REALM}/protocol/openid-connect/token", timeout=10, data={"grant_type": "authorization_code", "code": code[0], "redirect_uri": CALLBACK, "client_id": client,
                                                                                        "client_secret": os.environ["STORE_CLIENT_SECRET"], "code_verifier": self.verifier})
        answer.raise_for_status()
        return dict(answer.json())

    def enrol(self, person: str, password: str, passkey: Passkey) -> dict[str, Any]:
        """Password once, then create the passkey. Returns the tokens of this weaker sign-in."""
        page = self._send("POST", self._form(self.open("store-enrolment").text), data={"username": person, "password": password})
        user = re.search(r'userid\s*:\s*"([^"]+)"', page.text)
        if not user:
            raise Refused("Keycloak did not offer to create a passkey")
        return self._tokens("store-enrolment", self._send("POST", self._form(page.text), data=passkey.create(self._challenge(page.text), user[1])))

    def sign_in(self, passkey: Passkey, origin: str = PUBLIC) -> dict[str, Any]:
        page = self.open("store-portal")
        return self._tokens("store-portal", self._send("POST", self._form(page.text), data=passkey.sign(self._challenge(page.text), origin)))


def refresh(tokens: dict[str, Any]) -> httpx.Response:
    return httpx.post(f"{REALM}/protocol/openid-connect/token", timeout=10, data={"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": "store-portal", "client_secret": os.environ["STORE_CLIENT_SECRET"]})
