"""Supplier portal: an older application that still speaks SAML 2.0. The policy decides which orders a supplier sees."""

import re
import time
from html import escape
from typing import Annotated, Any

import httpx
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from onelogin.saml2.auth import OneLogin_Saml2_Auth
from onelogin.saml2.response import OneLogin_Saml2_Response
from onelogin.saml2.settings import OneLogin_Saml2_Settings
from starlette.responses import Response

from lab.common import REALM, REALM_PUBLIC
from lab.pages import Sessions, page, protect, table

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
protect(app)
SITE = "Northstar supplier portal"
sessions = Sessions("supplier_session")
waiting: dict[str, float] = {}  # request id and when it stops being acceptable
used: dict[str, float] = {}
ORDERS = [("PO-1007", "S-77", "Desk lamps", 240), ("PO-1012", "S-77", "Kettles", 120), ("PO-1015", "S-12", "Chairs", 60)]


def saml_settings() -> dict[str, Any]:
    metadata = httpx.get(f"{REALM}/protocol/saml/descriptor", timeout=10).text
    certificates = [re.sub(r"\s", "", c) for c in re.findall(r"<(?:\w+:)?X509Certificate>([^<]+)<", metadata)]
    return {
        "strict": True, "debug": False,
        "sp": {"entityId": "http://localhost:3002/metadata", "assertionConsumerService": {"url": "http://localhost:3002/acs", "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"}},
        "idp": {"entityId": REALM_PUBLIC, "singleSignOnService": {"url": f"{REALM_PUBLIC}/protocol/saml", "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"}, "x509certMulti": {"signing": certificates, "encryption": certificates[:1]}},
        "security": {"wantAssertionsSigned": True, "wantMessagesSigned": True, "rejectUnsolicitedResponsesWithInResponseTo": True, "requestedAuthnContext": False, "rejectDeprecatedAlgorithm": True},
    }


def auth(request: Request, form: dict[str, str] | None = None) -> OneLogin_Saml2_Auth:
    return OneLogin_Saml2_Auth({"https": "off", "http_host": "localhost:3002", "script_name": request.url.path, "get_data": dict(request.query_params), "post_data": form or {}}, saml_settings())


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metadata")
def metadata() -> Response:
    return Response(OneLogin_Saml2_Settings(saml_settings(), sp_validation_only=True).get_sp_metadata(), media_type="application/xml")


def visible(user: dict[str, Any], supplier: str) -> bool:
    """No answer from the policy means no."""
    question = {"subject": {"type": "user", "id": user["name"], "tenant": user["tenant"], "roles": user["roles"], "supplier_id": user["supplier_id"]}, "action": "order.read",
                "resource": {"type": "order", "tenant": "northstar", "supplier_id": supplier}, "context": {}}
    try:
        return httpx.post("http://opa:8181/v1/data/retail/authz/decision", json={"input": question}, timeout=3).json()["result"]["allow"] is True
    except (httpx.HTTPError, KeyError, ValueError):
        return False


@app.get("/", response_model=None)
def home(request: Request) -> HTMLResponse:
    user = sessions.get(request)
    if not user:
        return page(SITE, "See your open orders", '<p>Sign in with your company account. This older application uses SAML until it is replaced.</p><div class="actions"><a class="button main" href="/login">Sign in</a></div>')
    mine = [o for o in ORDERS if visible(user, o[1])]
    return page(SITE, f"Orders for supplier {user['supplier_id']}", f"<p>Signed in as {escape(user['name'])} through SAML. {len(ORDERS) - len(mine)} order of another supplier is hidden by the policy.</p>"
                + (table(["Order", "Item", "Quantity"], [[escape(o[0]), escape(o[2]), str(o[3])] for o in mine]) if mine else "<p>No orders are visible to you.</p>")
                + '<form method="post" action="/logout"><button>Sign out of this portal</button></form>')


@app.get("/login")
def login(request: Request) -> RedirectResponse:
    a = auth(request)
    target = a.login(return_to="http://localhost:3002/")
    # Kept on the server. The answer arrives as a form from Keycloak's address, and "lax" cookies are not sent with it,
    # so this checks that the portal asked, not that this same browser asked. See the lab limitations in the documentation.
    waiting[a.get_last_request_id()] = time.time() + 300
    return RedirectResponse(target, 303)


@app.post("/acs", response_model=None)
def acs(request: Request, SAMLResponse: Annotated[str, Form()], RelayState: Annotated[str, Form()] = "") -> Response:
    a = auth(request, {"SAMLResponse": SAMLResponse, "RelayState": RelayState})
    now = time.time()
    for old in [k for k, end in waiting.items() if end < now]:
        waiting.pop(old)
    for gone in [k for k, end in used.items() if end < now]:
        used.pop(gone)
    problem = "the response could not be read"
    try:
        answers = OneLogin_Saml2_Response(a.get_settings(), SAMLResponse).get_in_response_to()
        if answers not in waiting:
            problem = "it does not answer a sign-in that is in progress"
            raise ValueError
        a.process_response(request_id=answers)
        if a.get_errors() or not a.is_authenticated():
            problem = a.get_last_error_reason() or "it is not valid"
            raise ValueError
        if a.get_last_assertion_id() in used:
            problem = "it was used before"
            raise ValueError
    except Exception:  # the library raises many types for damaged input, and all of them mean no
        return page(SITE, "Sign-in refused", f'<p>The SAML response was not accepted: {escape(str(problem))}.</p><div class="actions"><a class="button" href="/">Start again</a></div>', 403)
    waiting.pop(answers)
    used[a.get_last_assertion_id()] = now + 600
    values = a.get_attributes()
    done = RedirectResponse("/", 303)
    sessions.new(done, {"name": a.get_nameid(), "supplier_id": (values.get("supplier_id") or [""])[0], "tenant": (values.get("tenant") or [""])[0], "roles": values.get("roles") or []})
    return done


@app.post("/logout")
def logout(request: Request) -> RedirectResponse:
    sessions.end(request)
    return RedirectResponse("/", 303)
