# Data architecture

## 1. Principles

1. **One place for content.** Every generated document is an immutable row in `artifact_versions`. Domain tables store searchable fields and point to it, so content is never held twice.
2. **Tenant isolation in the database.** Every tenant table has `organization_id` and a row-level security policy.
3. **Evidence is queryable.** Links between requirements, recommendations, findings, tests and artifacts are rows, not text.
4. **Checkpoints are not records.** LangGraph checkpoints allow a run to resume and can be deleted. Business history lives in the application tables.

## 2. Schemas and roles

| Schema | Contents | Roles with access |
|---|---|---|
| `app` | Requests, designs, artifacts, approvals | API, worker, promotion (each limited) |
| `audit` | Audit events | Insert for services; read for auditors through the API |
| `knowledge` | Documents and embeddings | API and worker, read; ingestion, write |
| `graph` | LangGraph checkpoints | Worker only |

Keycloak uses its own database on the same local server. No application role owns tables or can bypass row-level security. Migrations use a separate role that is not present in running services.

## 3. Core model

<!-- diagram: 12-data-model -->
```mermaid
erDiagram
  organizations ||--o{ users : has
  users ||--o{ user_roles : holds
  organizations ||--o{ architecture_requests : owns
  users ||--o{ architecture_requests : submits
  architecture_requests ||--o{ business_requirements : contains
  architecture_requests ||--o{ technical_requirements : contains
  architecture_requests ||--o{ agent_executions : runs
  agent_executions ||--o{ agent_findings : produces
  agent_executions ||--o{ tool_calls : makes
  architecture_requests ||--o{ artifacts : produces
  artifacts ||--|{ artifact_versions : "has immutable"
  artifact_versions ||--o{ approval_requests : "submitted as"
  approval_requests ||--o| approval_records : "decided by"
  users ||--o{ approval_records : decides
  artifact_versions ||--o{ policy_test_results : "tested by"
  architecture_requests ||--o{ security_assessments : receives
  security_assessments ||--o{ threat_models : includes
  security_assessments ||--o{ risk_register : raises
  architecture_requests ||--o{ trace_links : connects
```
<!-- /diagram -->

## 4. Tables

All primary keys are UUIDv7, which sort by time and index well. All tables have `created_at`; mutable tables also have `updated_at`.

**Specified tables**

| Group | Tables | Notes |
|---|---|---|
| Tenancy | `organizations`, `users`, `user_roles` | `users` maps to the Keycloak subject and holds no credentials. Keycloak is the source of roles; `user_roles` is a copy for display and reporting. |
| Requests | `architecture_requests`, `business_requirements`, `technical_requirements` | Includes status, budget and `graph_version` |
| Execution | `agent_executions`, `agent_findings` | Tokens, cost, duration, model, prompt version, trace id |
| Designs | `architecture_designs`, `identity_domains`, `authentication_designs`, `authorization_designs`, `identity_governance_designs`, `workload_identity_designs`, `architecture_roadmaps` | Searchable fields plus `artifact_version_id` |
| Assurance | `security_assessments`, `threat_models`, `risk_register`, `policy_artifacts`, `policy_test_results`, `evaluation_results` | Results reference the exact artifact hash that was tested |
| Delivery | `architecture_decision_records`, `implementation_artifacts` | |
| Control | `approval_records`, `audit_events` | Insert only |

**Added tables**

| Table | Why it is needed |
|---|---|
| `artifacts`, `artifact_versions` | Common versioning and hashing for everything that can be approved |
| `approval_requests` | Holds expiry and the exact version, separately from the decision |
| `trace_links` | Requirement-to-evidence traceability |
| `tool_calls` | Agent monitoring and audit of tool use |
| `privileged_access_designs`, `modernization_plans` | Agents 6 and 7 had no table |
| `registered_agents` | AI-agent registry: owner, purpose, tools, resources, scope, credential reference, expiry, status |
| `knowledge_documents`, `knowledge_chunks` | Versioned retrieval content |

### Key definitions

```sql
CREATE TABLE app.artifact_versions (
  id              uuid PRIMARY KEY,
  organization_id uuid NOT NULL REFERENCES app.organizations(id),
  artifact_id     uuid NOT NULL REFERENCES app.artifacts(id),
  version         integer NOT NULL CHECK (version > 0),
  schema_version  text NOT NULL,
  content         jsonb NOT NULL,
  sha256          char(64) NOT NULL,
  created_by_kind text NOT NULL CHECK (created_by_kind IN ('user', 'agent')),
  created_by      text NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (artifact_id, version)
);

CREATE TABLE app.approval_records (
  id                  uuid PRIMARY KEY,
  organization_id     uuid NOT NULL REFERENCES app.organizations(id),
  approval_request_id uuid NOT NULL UNIQUE REFERENCES app.approval_requests(id),
  artifact_version_id uuid NOT NULL REFERENCES app.artifact_versions(id),
  artifact_sha256     char(64) NOT NULL,
  decision            text NOT NULL CHECK (decision IN ('approved', 'rejected', 'revise')),
  approver_id         uuid NOT NULL REFERENCES app.users(id),
  policy_version      text NOT NULL,
  comments            text,
  valid_until         timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  CHECK ((decision = 'approved') = (valid_until IS NOT NULL))
);

ALTER TABLE app.artifact_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.artifact_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY one_organization ON app.artifact_versions
  USING (organization_id = current_setting('app.organization_id')::uuid)
  WITH CHECK (organization_id = current_setting('app.organization_id')::uuid);
```

The tenant setting is applied with `SET LOCAL` inside each transaction, so a pooled connection cannot carry it to the next request. If the setting is missing, the query fails instead of returning rows. `artifact_versions`, `approval_records` and `audit_events` grant no `UPDATE` or `DELETE`, and a trigger blocks both as a second safeguard.

## 5. Indexes

- `(organization_id, status, created_at DESC)` on requests and approval requests, for dashboard lists.
- `(organization_id, request_id)` on every child table.
- `(source_kind, source_id)` and `(target_kind, target_id)` on `trace_links`.
- A full-text (GIN) index on `knowledge_chunks`.
- `(organization_id, seq)` is the primary key of audit events.

An approximate vector index applies permission filters after finding candidates, so it can return too few results for a narrow scope. The knowledge base is small, so exact search is used and there is no HNSW index.

## 6. Checkpoints

The LangGraph PostgreSQL checkpointer creates tables without a tenant column. Access is controlled by keeping them in the `graph` schema, which only the worker role can read, and by always finding a `thread_id` through its tenant-checked request row. Neither the API nor users address a checkpoint directly.

## 7. Retention

The job `retention` removes a closed request with everything that belongs to it, once it is older than `RETENTION_DAYS` (730 in the chart, off on a developer machine). It uses a database function that only the maintenance role may call. The request behind the live policy is kept, and the removal itself is an audit event with the hashes of the removed versions and the decisions on them.

| Data | Kept |
|---|---|
| Requests, designs, approvals, checkpoints | Until the retention job removes them |
| Audit events | Never removed, because each one contains the hash of the one before |
| Prompt text | Not stored |
| Backups | 14 days |
| Redis data | Temporary; safe to lose |

A person's name in an audit event therefore stays. Take that into account in the data protection review.

If Redis is lost, queued jobs are rebuilt from request status in PostgreSQL. Encryption on disk is the task of the database service.
