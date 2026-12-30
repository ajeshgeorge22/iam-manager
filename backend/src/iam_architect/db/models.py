"""Database tables. Content lives once, in artifact_versions; other tables hold searchable fields."""

import uuid
from datetime import datetime
from typing import Any

import uuid_utils
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    FetchedValue,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column


def new_id() -> uuid.UUID:
    return uuid.UUID(bytes=uuid_utils.uuid7().bytes)


class Base(DeclarativeBase):
    metadata = MetaData(
        schema="app",
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        },
    )
    type_annotation_map = {
        uuid.UUID: UUID(as_uuid=True),
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
        str: Text,
    }


class Row:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Tenant(Row):
    @declared_attr
    def organization_id(cls) -> Mapped[uuid.UUID]:
        return mapped_column(ForeignKey("app.organizations.id"), nullable=False)


class PerRequest(Tenant):
    @declared_attr
    def request_id(cls) -> Mapped[uuid.UUID]:
        return mapped_column(ForeignKey("app.architecture_requests.id"), nullable=False)

    @declared_attr.directive
    def __table_args__(cls) -> tuple[Any, ...]:
        return (Index(None, "organization_id", "request_id"),)


class Updated:
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


# --- Tenancy ------------------------------------------------------------------


class Organization(Row, Base):
    __tablename__ = "organizations"
    slug: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]


class User(Tenant, Updated, Base):
    __tablename__ = "users"
    subject: Mapped[str] = mapped_column(unique=True)
    username: Mapped[str]
    display_name: Mapped[str]


class UserRole(Tenant, Base):
    """A copy for display and reports. The token issued by Keycloak is authoritative."""

    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role"),)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.users.id"))
    role: Mapped[str]


# --- Requests and execution ---------------------------------------------------


class ArchitectureRequest(Tenant, Updated, Base):
    __tablename__ = "architecture_requests"
    __table_args__ = (
        UniqueConstraint("organization_id", "number"),
        Index("ix_requests_list", "organization_id", "status", "created_at"),
    )
    number: Mapped[int]
    requester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.users.id"))
    title: Mapped[str]
    text: Mapped[str]
    domains: Mapped[list[Any]] = mapped_column(default=list)
    constraints: Mapped[list[Any]] = mapped_column(default=list)
    removed_data: Mapped[list[Any]] = mapped_column(default=list)
    status: Mapped[str] = mapped_column(default="queued")
    stage: Mapped[int] = mapped_column(default=0)
    stage_label: Mapped[str] = mapped_column(default="Queued")
    questions: Mapped[list[Any]] = mapped_column(default=list)
    clarifications: Mapped[list[Any]] = mapped_column(default=list)
    pending_resume: Mapped[dict[str, Any] | None]
    graph_version: Mapped[str]
    llm_mode: Mapped[str]
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str | None]
    trace_id: Mapped[str | None]
    completed_at: Mapped[datetime | None]


class BusinessRequirement(PerRequest, Base):
    __tablename__ = "business_requirements"
    key: Mapped[str]
    text: Mapped[str]


class TechnicalRequirement(PerRequest, Base):
    __tablename__ = "technical_requirements"
    key: Mapped[str]
    text: Mapped[str]


class AgentExecution(PerRequest, Base):
    __tablename__ = "agent_executions"
    agent: Mapped[str]
    task: Mapped[str] = mapped_column(default="")
    reason: Mapped[str] = mapped_column(default="")
    attempt: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(default="running")
    model: Mapped[str]
    prompt_version: Mapped[str]
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    duration_ms: Mapped[int | None]
    output_summary: Mapped[str | None]
    trace_id: Mapped[str | None]
    error: Mapped[str | None]
    finished_at: Mapped[datetime | None]


class AgentFinding(PerRequest, Base):
    __tablename__ = "agent_findings"
    execution_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.agent_executions.id"))
    agent: Mapped[str]
    key: Mapped[str]
    statement: Mapped[str]
    rationale: Mapped[str]
    confidence: Mapped[str]
    evidence: Mapped[list[Any]] = mapped_column(default=list)
    requirement_keys: Mapped[list[Any]] = mapped_column(default=list)


class ToolCall(PerRequest, Base):
    __tablename__ = "tool_calls"
    execution_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app.agent_executions.id"))
    agent: Mapped[str]
    tool: Mapped[str]
    allowed: Mapped[bool]
    reasons: Mapped[list[Any]] = mapped_column(default=list)
    status: Mapped[str]
    summary: Mapped[str] = mapped_column(default="")
    duration_ms: Mapped[int] = mapped_column(default=0)


# --- Artifacts and approval ---------------------------------------------------


class Artifact(PerRequest, Base):
    __tablename__ = "artifacts"
    kind: Mapped[str]
    name: Mapped[str]


class ArtifactVersion(Tenant, Base):
    """Immutable. The database refuses updates and deletes."""

    __tablename__ = "artifact_versions"
    __table_args__ = (
        UniqueConstraint("artifact_id", "version"),
        CheckConstraint("version > 0", name="positive_version"),
        CheckConstraint("created_by_kind IN ('user', 'agent', 'system')", name="known_author"),
    )
    artifact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.artifacts.id"))
    version: Mapped[int]
    schema_version: Mapped[str]
    content: Mapped[dict[str, Any]]
    sha256: Mapped[str] = mapped_column(CHAR(64))
    created_by_kind: Mapped[str]
    created_by: Mapped[str]


class ApprovalRequest(Tenant, Updated, Base):
    __tablename__ = "approval_requests"
    __table_args__ = (Index("ix_approval_requests_list", "organization_id", "status", "created_at"),)
    request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app.architecture_requests.id"))
    artifact_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.artifact_versions.id"))
    purpose: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")
    checks: Mapped[list[Any]] = mapped_column(default=list)
    expires_at: Mapped[datetime]


class ApprovalRecord(Tenant, Base):
    """Immutable, like the version it decides."""

    __tablename__ = "approval_records"
    __table_args__ = (
        CheckConstraint("decision IN ('approved', 'rejected', 'revise')", name="known_decision"),
        CheckConstraint("(decision = 'approved') = (valid_until IS NOT NULL)", name="approval_expires"),
    )
    approval_request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.approval_requests.id"), unique=True)
    artifact_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.artifact_versions.id"))
    artifact_sha256: Mapped[str] = mapped_column(CHAR(64))
    decision: Mapped[str]
    approver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.users.id"))
    comments: Mapped[str] = mapped_column(default="")
    valid_until: Mapped[datetime | None]


class TraceLink(PerRequest, Base):
    __tablename__ = "trace_links"
    source_kind: Mapped[str]
    source_id: Mapped[str]
    relation: Mapped[str]
    target_kind: Mapped[str]
    target_id: Mapped[str]


# --- Designs: searchable fields that point at an artifact version ---------------


class DesignRow(PerRequest):
    title: Mapped[str]
    summary: Mapped[str]
    attributes: Mapped[dict[str, Any]] = mapped_column(default=dict)

    @declared_attr
    def artifact_version_id(cls) -> Mapped[uuid.UUID]:
        return mapped_column(ForeignKey("app.artifact_versions.id"), nullable=False)


class ArchitectureDesign(DesignRow, Base):
    __tablename__ = "architecture_designs"


class AuthenticationDesign(DesignRow, Base):
    __tablename__ = "authentication_designs"


class AuthorizationDesign(DesignRow, Base):
    __tablename__ = "authorization_designs"


class IdentityGovernanceDesign(DesignRow, Base):
    __tablename__ = "identity_governance_designs"


class WorkloadIdentityDesign(DesignRow, Base):
    __tablename__ = "workload_identity_designs"


class PrivilegedAccessDesign(DesignRow, Base):
    __tablename__ = "privileged_access_designs"


class ModernizationPlanRow(DesignRow, Base):
    __tablename__ = "modernization_plans"


class ArchitectureRoadmap(DesignRow, Base):
    __tablename__ = "architecture_roadmaps"


class SecurityAssessment(DesignRow, Base):
    __tablename__ = "security_assessments"


class ThreatModel(DesignRow, Base):
    __tablename__ = "threat_models"


class ImplementationArtifact(DesignRow, Base):
    __tablename__ = "implementation_artifacts"


class PolicyArtifact(DesignRow, Base):
    __tablename__ = "policy_artifacts"


class IdentityDomain(PerRequest, Base):
    __tablename__ = "identity_domains"
    name: Mapped[str]
    population: Mapped[str]
    assurance: Mapped[str]


class ArchitectureDecisionRecord(PerRequest, Base):
    __tablename__ = "architecture_decision_records"
    number: Mapped[int]
    title: Mapped[str]
    context: Mapped[str]
    decision: Mapped[str]
    consequences: Mapped[str]


class RiskEntry(PerRequest, Base):
    __tablename__ = "risk_register"
    key: Mapped[str]
    title: Mapped[str]
    severity: Mapped[str]
    likelihood: Mapped[str]
    impact: Mapped[str]
    mitigation: Mapped[str]
    source: Mapped[str]
    status: Mapped[str] = mapped_column(default="open")


class PolicyTestResult(PerRequest, Base):
    __tablename__ = "policy_test_results"
    artifact_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.artifact_versions.id"))
    sha256: Mapped[str] = mapped_column(CHAR(64))
    suite: Mapped[str]
    status: Mapped[str]
    passed: Mapped[int] = mapped_column(default=0)
    failed: Mapped[int] = mapped_column(default=0)
    details: Mapped[list[Any]] = mapped_column(default=list)


# --- Agent registry and evidence ------------------------------------------------


class RegisteredAgent(Tenant, Updated, Base):
    __tablename__ = "registered_agents"
    __table_args__ = (
        CheckConstraint("status IN ('requested','active','suspended','revoked','rejected')", name="known_status"),
    )
    name: Mapped[str]
    spiffe_id: Mapped[str] = mapped_column(unique=True)
    owner: Mapped[str]
    # The owner's user name in the directory. When that account ends, the agent is suspended.
    owner_account: Mapped[str | None]
    purpose: Mapped[str]
    tools: Mapped[list[Any]] = mapped_column(default=list)
    scopes: Mapped[list[Any]] = mapped_column(default=list)
    delegation: Mapped[str] = mapped_column(default="own authority")
    credential_reference: Mapped[str]
    status: Mapped[str] = mapped_column(default="requested")
    expires_at: Mapped[datetime]
    proposer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.users.id"))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app.users.id"))


class EvaluationResult(Tenant, Base):
    __tablename__ = "evaluation_results"
    __table_args__ = (Index(None, "organization_id", "suite", "created_at"),)
    suite: Mapped[str]
    run_id: Mapped[str]
    name: Mapped[str]
    status: Mapped[str]
    integration: Mapped[str] = mapped_column(default="live")
    detail: Mapped[str] = mapped_column(default="")
    evidence: Mapped[dict[str, Any]] = mapped_column(default=dict)
    duration_ms: Mapped[int] = mapped_column(default=0)


class AuditEvent(Base):
    """Insert only. A database trigger fills in the hash chain."""

    __tablename__ = "audit_events"
    __table_args__ = {"schema": "audit"}
    # Counted by a database trigger, separately for each organisation.
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False, server_default=FetchedValue())
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app.organizations.id"), primary_key=True)
    actor_kind: Mapped[str]
    actor: Mapped[str]
    action: Mapped[str]
    target_kind: Mapped[str]
    target_id: Mapped[str]
    decision: Mapped[str]
    details: Mapped[dict[str, Any]] = mapped_column(default=dict)
    trace_id: Mapped[str | None]
    occurred_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())
    prev_hash: Mapped[str] = mapped_column(server_default="")
    hash: Mapped[str] = mapped_column(server_default="")


# --- Knowledge ------------------------------------------------------------------


class KnowledgeDocument(Row, Base):
    """organization_id is null for shared standards and set for a tenant's private documents."""

    __tablename__ = "documents"
    __table_args__ = ({"schema": "knowledge"},)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app.organizations.id"))
    source_id: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    version: Mapped[str]
    url: Mapped[str] = mapped_column(default="")
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)


class KnowledgeChunk(Row, Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "section"),
        Index("ix_chunks_search", "search", postgresql_using="gin"),
        {"schema": "knowledge"},
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("app.organizations.id"))
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("knowledge.documents.id"))
    position: Mapped[int] = mapped_column(Integer)
    section: Mapped[str]
    text: Mapped[str]
    embedding: Mapped[Any] = mapped_column(Vector(384))
    search: Mapped[Any] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', section || ' ' || text)", persisted=True)
    )
