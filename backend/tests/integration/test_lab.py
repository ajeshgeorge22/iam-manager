"""The identity lab: every demonstration, and SAML responses that must be refused. Skipped if the lab is not running."""

import base64
import html
import os
import re
import xml.etree.ElementTree as ET

import httpx
import pytest

PORTAL, KEYCLOAK = "http://supplier-portal:8000", "http://keycloak:8080"


@pytest.fixture(scope="module", autouse=True)
def lab_running():
    try:
        state = httpx.get("http://lab-runner:8000/status", timeout=10).json()
    except httpx.ConnectError:
        pytest.skip("the identity lab is not running")
    assert all(state.values()), f"part of the lab does not work: {state}"


@pytest.mark.parametrize(("demo", "least"), [("authorization", 13), ("agent", 13), ("lifecycle", 8)])
def test_demonstration_matches_every_expectation(maya, demo, least):
    reply = maya.post(f"/lab/demos/{demo}/run")
    assert reply.status_code == 200, reply.text
    results = reply.json()["results"]
    assert [r["name"] for r in results if r["status"] != "passed"] == []
    assert len(results) >= least


def test_demonstrations_need_a_signature():
    assert httpx.post("http://lab-runner:8000/demos/agent").status_code == 403


def test_lifecycle_events_need_a_signature():
    assert httpx.post("http://lifecycle:8000/events", json={"kind": "leaver", "person": "alex"}).status_code == 403


def saml_answer(username: str = "sasha") -> str:
    """Sign in at Keycloak and return the signed SAML response without delivering it."""
    with httpx.Client(timeout=20) as portal, httpx.Client(headers={"Host": "localhost:8080"}, timeout=20) as idp:
        target = portal.get(f"{PORTAL}/login").headers["location"].replace("http://localhost:8080", KEYCLOAK)
        page = idp.get(target)
        action = html.unescape(re.search(r'action="([^"]+)"', page.text)[1]).replace("http://localhost:8080", KEYCLOAK)
        cookies = "; ".join(f"{c.name}={c.value}" for c in idp.cookies.jar)
        done = idp.post(action, data={"username": username, "password": os.environ["DEMO_PASSWORD"]}, headers={"Cookie": cookies})
        return html.unescape(re.search(r'name="SAMLResponse"\s+value="([^"]+)"', done.text, re.I)[1])


def deliver(answer: str) -> httpx.Response:
    return httpx.post(f"{PORTAL}/acs", data={"SAMLResponse": answer}, follow_redirects=False, timeout=20)


def test_supplier_signs_in_and_sees_only_their_orders():
    accepted = deliver(saml_answer())
    assert accepted.status_code == 303, accepted.text
    page = httpx.get(f"{PORTAL}/", headers={"Cookie": accepted.headers["set-cookie"].split(";")[0]}).text
    assert "PO-1007" in page and "PO-1012" in page and "PO-1015" not in page


def test_saml_response_works_only_once():
    answer = saml_answer()
    assert deliver(answer).status_code == 303
    assert deliver(answer).status_code == 403


def test_changed_saml_response_is_refused():
    text = base64.b64decode(saml_answer()).decode()
    assert "S-77" in text
    assert deliver(base64.b64encode(text.replace("S-77", "S-12").encode()).decode()).status_code == 403


def test_unsigned_saml_response_is_refused():
    root = ET.fromstring(base64.b64decode(saml_answer()))
    for parent in list(root.iter()):
        for child in list(parent):
            if child.tag.endswith("}Signature"):
                parent.remove(child)
    assert deliver(base64.b64encode(ET.tostring(root)).decode()).status_code == 403


def test_unrequested_saml_response_is_refused():
    text = base64.b64decode(saml_answer()).decode()
    assert deliver(base64.b64encode(re.sub(r'InResponseTo="[^"]+"', "", text).encode()).decode()).status_code == 403
    assert deliver("bm90IHhtbA==").status_code == 403


def test_agent_tokens_do_not_open_the_platform():
    """A token from the shop realm must not work on the platform's own API."""
    reply = httpx.get("http://api:8000/api/v1/me", headers={"Authorization": "Bearer eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ4In0.eA"})
    assert reply.status_code == 401
