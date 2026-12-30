"""Deterministic controls, tested without any service."""

import httpx
import pytest

from iam_architect.core import opa
from iam_architect.core.hashing import sha256_of, sign, verify
from iam_architect.core.redaction import redact
from iam_architect.validators.checks import diagram_problems, find_conflicts, output_problems, uncovered_requirements
from iam_architect.validators.waves import order_waves


def test_hash_ignores_key_order_and_changes_with_content():
    assert sha256_of({"a": 1, "b": [1, 2]}) == sha256_of({"b": [1, 2], "a": 1})
    assert sha256_of({"b": [2, 1], "a": 1}) != sha256_of({"b": [1, 2], "a": 1})


def test_signature():
    assert verify("k", b"body", sign("k", b"body"))
    assert not verify("k", b"body2", sign("k", b"body"))
    assert not verify("other", b"body", sign("k", b"body"))


@pytest.mark.parametrize("secret", [
    "password=Hunter2Hunter2", "AKIAIOSFODNN7EXAMPLE", "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJlc2lnbmF0dXJl",
    "-----BEGIN PRIVATE KEY-----\nMIIabc\n-----END PRIVATE KEY-----",
])
def test_secrets_are_removed(secret):
    clean, kinds = redact(f"Our setup uses {secret} today")
    assert secret not in clean and kinds


def test_ordinary_text_is_kept():
    text = "Design passwordless sign-in with token exchange and secret rotation for 2,000 stores."
    assert redact(text) == (text, [])


def test_waves_follow_dependencies():
    apps = [{"name": "directory", "depends_on": ["warehouse"]}, {"name": "warehouse", "depends_on": ["portal"]}, {"name": "portal", "depends_on": []}]
    assert order_waves(apps) == [["portal"], ["warehouse"], ["directory"]]
    with pytest.raises(ValueError):
        order_waves([{"name": "a", "depends_on": ["b"]}, {"name": "b", "depends_on": ["a"]}])


def test_conflicts_are_found_and_resolved():
    decisions = {"x": {"ttl": {"value": "5", "reason": ""}}, "y": {"ttl": {"value": "10", "reason": ""}}}
    assert [c["key"] for c in find_conflicts(decisions, [])] == ["ttl"]
    assert find_conflicts(decisions, [{"key": "ttl", "value": "5", "reason": ""}]) == []


def test_requirement_without_an_answer_is_reported():
    design = {"recommendations": [{"requirement_keys": ["BR-01"]}]}
    assert uncovered_requirements([{"key": "BR-01"}, {"key": "TR-01"}], [design]) == ["TR-01"]


@pytest.mark.parametrize("diagram", ['flowchart LR\n  a --> b\n  click a "javascript:alert(1)"', "flowchart LR\n  a[<script>x</script>]", '%%{init: {"securityLevel":"loose"}}%%\nflowchart LR\n  a-->b'])
def test_unsafe_diagrams_are_refused(diagram):
    assert diagram_problems("d", diagram)


def _opa(monkeypatch, handler):
    monkeypatch.setattr(opa, "_client", httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://opa"))


@pytest.mark.parametrize("reply", [
    httpx.Response(500), httpx.Response(200, json={}), httpx.Response(200, json={"result": {"allow": "true", "reasons": []}}),
    httpx.Response(200, json={"result": {"allow": 1, "reasons": []}}), httpx.Response(200, text="not json"), httpx.Response(200, json={"result": True}),
])
async def test_any_unexpected_opa_answer_is_a_denial(monkeypatch, reply):
    _opa(monkeypatch, lambda _: reply)
    decision = await opa.decide("platform/authz/decision", {"action": "artifact.approve"})
    assert not decision.allow and not decision.available


async def test_unreachable_opa_is_a_denial(monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("down", request=request)

    _opa(monkeypatch, refuse)
    assert not (await opa.decide("platform/authz/decision", {})).allow


def test_invented_citation_is_a_problem():
    from iam_architect.llm.scripted_content import Brief, governance
    from iam_architect.schemas.designs import IdentityGovernanceDesign

    content = governance(Brief("x"))
    content["recommendations"][0]["evidence"] = [{"kind": "source", "source_id": "NIST-INVENTED"}]
    content["recommendations"][0]["requirement_keys"] = ["BR-99"]
    problems = " ".join(output_problems(IdentityGovernanceDesign.model_validate(content), {"SCIM"}, {"BR-01"}))
    assert "NIST-INVENTED" in problems and "BR-99" in problems
