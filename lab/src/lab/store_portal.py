"""Store portal: OpenID Connect with PKCE and a passkey. Sign-in with a password is refused here."""

import base64
import hashlib
import hmac
import os
import secrets
from html import escape
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.responses import Response

from lab.common import INVENTORY, REALM, REALM_PUBLIC
from lab.pages import Sessions, page, protect, table

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
protect(app)
SITE, CALLBACK = "Northstar store portal", "http://localhost:3001/callback"
sessions, pending = Sessions("store_session"), Sessions("store_login")
keys = jwt.PyJWKClient(f"{REALM}/protocol/openid-connect/certs", cache_keys=True)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_model=None)
def home(request: Request) -> HTMLResponse:
    user = sessions.get(request)
    if not user:
        return page(SITE, "Sign in to your store", "<p>Use the passkey on your phone, badge or security key. There is no password and no text message.</p>"
                    '<div class="actions"><a class="button main" href="/login">Sign in with a passkey</a><a class="button" href="/enrol">Create a passkey</a></div>'
                    "<p>New colleagues create a passkey once, with the starting password from their manager.</p>")
    c = user["claims"]
    rows = []
    for store in ("0412", "0413", "0977"):
        try:
            reply = httpx.get(f"{INVENTORY}/inventory/{store}", headers={"Authorization": f"Bearer {user['access_token']}"}, timeout=10)
            answer = ", ".join(f"{i['name']} {i['quantity']}" for i in reply.json()["items"]) if reply.is_success else reply.json().get("detail", "")
            rows.append([store, f'<span class="{"yes" if reply.is_success else "no"}">{"Allowed" if reply.is_success else "Refused"}</span>', escape(str(answer))])
        except (httpx.HTTPError, ValueError):
            rows.append([store, '<span class="no">No answer</span>', "The inventory service is not reachable"])
    strong = c.get("acr") == "phishing_resistant"
    advice = "" if strong else '<p>This sign-in used a password, so it can only create a passkey. The inventory service refuses it.</p><div class="actions"><a class="button main" href="/login">Now sign in with your passkey</a></div>'
    return page(SITE, f"Hello {c.get('given_name') or c.get('preferred_username')}", advice
                + table(["Your sign-in", ""], [["Method", "Passkey" if strong else "Password, for creating a passkey only"], ["Assurance (acr)", f"<code>{escape(str(c.get('acr')))}</code>"], ["Store", escape(str(c.get("store")))], ["Region", escape(str(c.get("region")))]])
                + "<h2>Stock</h2><p>The inventory service asks the policy about each store separately.</p>" + table(["Store", "Decision", "Answer"], rows)
                + '<form method="post" action="/logout"><button>Sign out</button></form>')


def begin(client: str) -> RedirectResponse:
    verifier, state, nonce = (secrets.token_urlsafe(48) for _ in range(3))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = {"client_id": client, "redirect_uri": CALLBACK, "response_type": "code", "scope": "openid profile", "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256"}
    reply = RedirectResponse(f"{REALM_PUBLIC}/protocol/openid-connect/auth?{urlencode(query)}", 303)
    pending.new(reply, {"verifier": verifier, "state": state, "nonce": nonce, "client": client})
    return reply


@app.get("/login")
def login() -> RedirectResponse:
    return begin("store-portal")


@app.get("/enrol")
def enrol() -> RedirectResponse:
    return begin("store-enrolment")


@app.get("/callback", response_model=None)
def callback(request: Request, code: str = "", state: str = "", iss: str = "") -> Response:
    started = pending.end(request)
    if not started or not code or not hmac.compare_digest(state, started["state"]) or iss != REALM_PUBLIC:
        return page(SITE, "Sign-in did not finish", '<p>The answer did not match a sign-in from this browser.</p><div class="actions"><a class="button" href="/">Start again</a></div>', 400)
    reply = httpx.post(f"{REALM}/protocol/openid-connect/token", timeout=10, data={"grant_type": "authorization_code", "code": code, "redirect_uri": CALLBACK, "client_id": started["client"],
                                                                                   "client_secret": os.environ["STORE_CLIENT_SECRET"], "code_verifier": started["verifier"]})
    if reply.is_error:
        return page(SITE, "Sign-in did not finish", '<p>Keycloak refused the code.</p><div class="actions"><a class="button" href="/">Start again</a></div>', 400)
    tokens: dict[str, Any] = reply.json()
    c = jwt.decode(tokens["id_token"], keys.get_signing_key_from_jwt(tokens["id_token"]).key, algorithms=["RS256"], audience=started["client"], issuer=REALM_PUBLIC)
    if not hmac.compare_digest(str(c.get("nonce", "")), started["nonce"]):
        return page(SITE, "Sign-in did not finish", "<p>The identity token was made for another sign-in.</p>", 400)
    done = RedirectResponse("/", 303)
    sessions.new(done, {"claims": c, "access_token": tokens["access_token"], "id_token": tokens["id_token"]})
    return done


@app.post("/logout", response_model=None)
def logout(request: Request) -> Response:
    user = sessions.end(request)
    if not user:
        return RedirectResponse("/", 303)
    return RedirectResponse(f"{REALM_PUBLIC}/protocol/openid-connect/logout?{urlencode({'id_token_hint': user['id_token'], 'post_logout_redirect_uri': 'http://localhost:3001/'})}", 303)
