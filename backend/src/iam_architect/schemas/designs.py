"""Typed outputs of every agent. Lists of typed items are used instead of free-form
dictionaries, because dictionary fields can come back empty under JSON-schema output."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Level = Literal["low", "medium", "high"]
Severity = Literal["low", "medium", "high", "critical"]
AgentName = Literal[
    "architecture", "authentication", "authorization", "governance", "nonhuman",
    "pam_pki", "modernization", "security", "engineering", "advisory",
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Strict):
    kind: Literal["source", "assumption"]
    source_id: str = ""
    section: str = ""
    note: str = ""


class Recommendation(Strict):
    key: str
    statement: str
    rationale: str
    requirement_keys: list[str]
    evidence: list[Evidence] = Field(min_length=1)
    confidence: Level


class DesignDecision(Strict):
    """A setting other agents may also decide. Differing values for one key are a conflict."""

    key: str
    value: str
    reason: str


class RiskItem(Strict):
    title: str
    likelihood: Level
    impact: Level
    mitigation: str


class Diagram(Strict):
    name: str
    title: str
    mermaid: str


class AgentOutput(Strict):
    summary: str
    recommendations: list[Recommendation] = Field(min_length=1)
    decisions: list[DesignDecision] = []
    assumptions: list[str] = []
    open_questions: list[str] = []
    risks: list[RiskItem] = []
    diagrams: list[Diagram] = []


# --- Intake and supervision -----------------------------------------------------


class RequirementItem(Strict):
    key: str
    text: str


class DomainMatch(Strict):
    domain: AgentName
    reason: str


class Classification(Strict):
    title: str
    domains: list[DomainMatch]
    business_requirements: list[RequirementItem]
    technical_requirements: list[RequirementItem]
    constraints: list[str]
    missing: list[str]


class PlannedAgent(Strict):
    agent: AgentName
    reason: str
    task: str


class SupervisorPlan(Strict):
    agents: list[PlannedAgent]


class ResolvedDecision(Strict):
    key: str
    value: str
    reason: str


class Reconciliation(Strict):
    resolved: list[ResolvedDecision]


# --- 1 Enterprise architecture --------------------------------------------------


class Domain(Strict):
    name: str
    population: str
    identity_provider: str
    directory: str
    assurance: str


class TrustBoundary(Strict):
    name: str
    crossing: str
    control: str


class RoadmapItem(Strict):
    name: str
    start_quarter: int = Field(ge=1, le=16)
    quarters: int = Field(ge=1, le=12)
    outcomes: list[str]
    depends_on: list[str] = []


class IAMArchitectureDesign(AgentOutput):
    current_state: list[str]
    principles: list[str]
    domains: list[Domain]
    trust_boundaries: list[TrustBoundary]
    federation_patterns: list[str]
    roadmap: list[RoadmapItem]


# --- 2 Authentication -----------------------------------------------------------


class AuthenticationMethod(Strict):
    population: str
    credential: Literal["security_key", "platform_passkey", "synced_passkey", "partner_federation"]
    assurance: Literal["AAL1", "AAL2", "AAL3"]
    shared_device: bool
    fallbacks: list[str]
    session_max_minutes: int
    idle_minutes: int
    recovery: str
    how_it_works: str


class FederationLink(Strict):
    party: str
    protocol: Literal["OIDC", "SAML 2.0", "OAuth 2.0"]
    notes: str


class AuthenticationArchitecture(AgentOutput):
    methods: list[AuthenticationMethod] = Field(min_length=1)
    oauth_flows: list[str]
    federation: list[FederationLink]
    device_trust: list[str]
    lost_device: list[str]


# --- 3 Authorization ------------------------------------------------------------


class RoleDefinition(Strict):
    name: str
    description: str
    permissions: list[str]


class AttributeDefinition(Strict):
    name: str
    source: str
    used_for: str


class AuthorizationArchitecture(AgentOutput):
    roles: list[RoleDefinition]
    attributes: list[AttributeDefinition]
    enforcement_points: list[str]
    policy_id: str
    rego: str
    change_note: str


# --- 4 Governance ---------------------------------------------------------------


class LifecycleEvent(Strict):
    event: Literal["joiner", "mover", "leaver"]
    trigger: str
    steps: list[str]
    target_minutes: int


class SodRule(Strict):
    name: str
    conflicting: list[str]
    exception: str


class AccessReview(Strict):
    scope: str
    frequency: str
    reviewer: str


class AttributeMapping(Strict):
    source: str
    target: str


class IdentityGovernanceDesign(AgentOutput):
    authoritative_sources: list[str]
    lifecycle: list[LifecycleEvent]
    leaver_sla_minutes: int
    sod_rules: list[SodRule]
    reviews: list[AccessReview]
    scim_mappings: list[AttributeMapping]
    orphan_handling: list[str]


# --- 5 Non-human identity -------------------------------------------------------


class AgentClass(Strict):
    name: str
    purpose: str
    owner_role: str
    identity_pattern: str
    shared_identity: bool
    credential: str
    credential_ttl_minutes: int
    delegation: str
    allowed: list[str]


class NonHumanIdentityDesign(AgentOutput):
    agent_classes: list[AgentClass] = Field(min_length=1)
    token_exchange: list[str]
    kill_switch: list[str]
    audit_fields: list[str]


# --- 6 PAM and PKI --------------------------------------------------------------


class JitAccess(Strict):
    max_minutes: int
    approver: str
    conditions: list[str]


class BreakGlass(Strict):
    accounts: int
    storage: str
    alerting: bool
    review_hours: int


class Certificate(Strict):
    name: str
    kind: Literal["root", "issuing", "workload", "server"]
    ttl_hours: int
    renewal: str


class PrivilegedAccessAndPKIDesign(AgentOutput):
    standing_privilege: bool
    jit: JitAccess
    break_glass: BreakGlass
    certificates: list[Certificate]
    secrets: list[str]


# --- 7 Modernization ------------------------------------------------------------


class LegacyApplication(Strict):
    name: str
    protocol: str
    criticality: Level
    complexity: Level
    pattern: str
    depends_on: list[str] = []


class MigrationWave(Strict):
    number: int
    name: str
    applications: list[str]
    weeks: int
    rollback: str = Field(min_length=1)
    exit_criteria: list[str]


class IAMModernizationPlan(AgentOutput):
    applications: list[LegacyApplication]
    waves: list[MigrationWave]
    coexistence: list[str]
    decommissioning: list[str]


# --- 8 Security review ----------------------------------------------------------


class Threat(Strict):
    key: str
    title: str
    stride: Literal[
        "Spoofing", "Tampering", "Repudiation", "Information disclosure", "Denial of service", "Elevation of privilege"
    ]
    boundary: str
    likelihood: Level
    impact: Level
    mitigation: str


class SecurityFinding(Strict):
    key: str
    title: str
    severity: Severity
    blocking: bool
    detail: str
    recommendation: str
    affected_agent: str
    source: str


class ControlMapping(Strict):
    control: str
    reference: str
    status: Literal["designed", "needs organisation", "gap"]


class IAMSecurityAssessment(AgentOutput):
    verdict: Literal["pass", "pass with conditions", "redesign"]
    threats: list[Threat] = Field(min_length=1)
    findings: list[SecurityFinding]
    controls: list[ControlMapping]


# --- 9 Implementation -----------------------------------------------------------


class GeneratedFile(Strict):
    path: str = Field(pattern=r"^[\w][\w./-]{0,120}$")
    language: Literal["python", "rego", "terraform", "json", "yaml", "markdown", "text"]
    purpose: str
    content: str


class IAMImplementationPackage(AgentOutput):
    files: list[GeneratedFile] = Field(min_length=1)
    run_notes: list[str]


# --- 10 Advisory ----------------------------------------------------------------


class DecisionRecord(Strict):
    number: int
    title: str
    context: str
    decision: str
    alternatives: list[str]
    consequences: str


class VendorScore(Strict):
    option: str
    criterion: str
    score: int = Field(ge=1, le=5)
    note: str


class Kpi(Strict):
    name: str
    baseline: str
    target: str
    data_source: str


class ArchitectureGovernancePackage(AgentOutput):
    decision_records: list[DecisionRecord]
    options: list[VendorScore]
    kpis: list[Kpi]
    engineering_standards: list[str]


OUTPUTS: dict[str, type[AgentOutput]] = {
    "architecture": IAMArchitectureDesign,
    "authentication": AuthenticationArchitecture,
    "authorization": AuthorizationArchitecture,
    "governance": IdentityGovernanceDesign,
    "nonhuman": NonHumanIdentityDesign,
    "pam_pki": PrivilegedAccessAndPKIDesign,
    "modernization": IAMModernizationPlan,
    "security": IAMSecurityAssessment,
    "engineering": IAMImplementationPackage,
    "advisory": ArchitectureGovernancePackage,
}
