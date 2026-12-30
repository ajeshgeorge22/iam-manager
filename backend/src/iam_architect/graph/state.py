"""Shared workflow state. Large content stays in the artifact store; state holds references."""

from typing import Annotated, Any, TypedDict

GRAPH_VERSION = "1"

Ref = dict[str, Any]  # artifact_id, version_id, version, sha256


def merge(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    return {**(left or {}), **(right or {})}


def add_counts(left: dict[str, int] | None, right: dict[str, int] | None) -> dict[str, int]:
    total = dict(left or {})
    for key, value in (right or {}).items():
        total[key] = total.get(key, 0) + value
    return total


def append(left: list[Any] | None, right: list[Any] | None) -> list[Any]:
    return [*(left or []), *(right or [])]


class DesignRefs(TypedDict, total=False):
    architecture_design: Ref
    authentication_design: Ref
    authorization_design: Ref
    governance_design: Ref
    nonhuman_identity_design: Ref
    pam_pki_design: Ref
    modernization_plan: Ref


class Shared(DesignRefs, total=False):
    """What a specialist may write back."""

    agent_findings: Annotated[dict[str, Any], merge]
    decisions: Annotated[dict[str, Any], merge]
    retry_count: Annotated[dict[str, int], add_counts]
    error_events: Annotated[list[dict[str, Any]], append]


class GraphState(Shared, total=False):
    request_id: str
    organization_id: str
    user_id: str
    user_roles: list[str]
    graph_version: str
    business_requirements: list[dict[str, str]]
    technical_requirements: list[dict[str, str]]
    iam_domains: list[dict[str, str]]
    architecture_constraints: list[str]
    missing: list[str]
    selected_agents: list[dict[str, Any]]
    resolved_decisions: list[dict[str, Any]]
    package: Ref
    security_assessment: Ref
    security_passed: bool
    policy_validation_results: dict[str, Any]
    approval_status: str
    approval_metadata: dict[str, Any]
    implementation_artifacts: Ref
    security_test_results: list[dict[str, Any]]
    final_deliverables: Ref
    workflow_status: str
    stop_reason: str


class SpecialistState(Shared, total=False):
    request_id: str
    organization_id: str
    agent: str
    task: str
    reason: str
    feedback: list[str]
    context: dict[str, Any]
    extra_query: str
