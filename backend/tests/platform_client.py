"""Signs in like a browser does: authorization code with PKCE through Keycloak's own login page."""

import base64
import hashlib
import html
import os
import re
import secrets
import time
from urllib.parse import parse_qs, urlsplit

import httpx

PUBLIC, INSIDE = "http://localhost:8080", "http://keycloak:8080"
API = os.environ.get("API_URL", "http://api:8000")


def login(username: str, password: str | None = None) -> dict:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    realm = f"{INSIDE}/realms/northstar/protocol/openid-connect"
    redirect = "http://localhost:3000/api/auth/callback"
    # Keycloak builds its links for the browser's address, so they are mapped to the container address here.
    headers = {"Host": "localhost:8080"}
    with httpx.Client(headers=headers, timeout=20) as http:
        page = http.get(f"{realm}/auth", params={"client_id": "iam-architect-web", "redirect_uri": redirect, "response_type": "code", "scope": "openid", "state": "s",
                                                 "code_challenge": challenge, "code_challenge_method": "S256"})
        action = html.unescape(re.search(r'action="([^"]+)"', page.text)[1]).replace(PUBLIC, INSIDE)
        cookies = "; ".join(f"{c.name}={c.value}" for c in http.cookies.jar)
        answer = http.post(action, data={"username": username, "password": password or os.environ["DEMO_PASSWORD"]}, headers={"Cookie": cookies})
        if answer.status_code != 302:
            raise PermissionError("sign-in refused")
        code = parse_qs(urlsplit(answer.headers["location"]).query)["code"][0]
        tokens = http.post(f"{realm}/token", data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect, "client_id": "iam-architect-web",
                                                   "client_secret": os.environ["WEB_CLIENT_SECRET"], "code_verifier": verifier})
        tokens.raise_for_status()
        return tokens.json()


class Person:
    """An API session for one sample person. Signs in again before the token expires."""

    def __init__(self, username: str) -> None:
        self.username, self._until, self._token = username, 0.0, ""

    @property
    def token(self) -> str:
        if time.time() > self._until:
            tokens = login(self.username)
            self._token, self._until = tokens["access_token"], time.time() + tokens["expires_in"] - 30
        return self._token

    def call(self, method: str, path: str, **options) -> httpx.Response:
        return httpx.request(method, f"{API}/api/v1{path}", headers={"Authorization": f"Bearer {self.token}"}, timeout=120, **options)

    def get(self, path: str, **options):
        reply = self.call("GET", path, **options)
        reply.raise_for_status()
        return reply.json()

    def post(self, path: str, body: dict | None = None) -> httpx.Response:
        return self.call("POST", path, json=body or {})

    def submit(self, text: str) -> str:
        reply = self.post("/architecture/requests", {"text": text})
        assert reply.status_code == 201, reply.text
        return reply.json()["id"]

    def wait(self, request_id: str, *wanted: str, seconds: int = 120) -> dict:
        end, request = time.time() + seconds, {"status": "unknown", "stage_label": "no answer"}
        while time.time() < end:
            reply = self.call("GET", f"/architecture/requests/{request_id}")
            if reply.status_code == 429:  # polling several requests can reach the limit for one person
                time.sleep(5)
                continue
            reply.raise_for_status()
            request = reply.json()
            if request["status"] in wanted:
                return request
            if request["status"] in ("needs_attention", "cancelled", "rejected", "completed", "needs_input", "awaiting_approval"):
                raise AssertionError(f"stopped at {request['status']}: {request['error']}")
            time.sleep(1)
        raise AssertionError(f"still {request['status']} ({request['stage_label']}) after {seconds} seconds")

    def pending(self, request_id: str, purpose: str = "design") -> dict:
        return next(a for a in self.get("/approvals") if a["request_id"] == request_id and a["purpose"] == purpose and a["status"] == "pending")

    def decide(self, request_id: str, action: str, comments: str = "") -> httpx.Response:
        version = self.pending(request_id)["version"]
        return self.post(f"/architecture/requests/{request_id}/{action}", {"version_id": version["version_id"], "sha256": version["sha256"], "comments": comments})
