# Requirements

IAM Architect AI turns a written IAM requirement into an architecture package that has been checked by tools and approved by a person: designs, diagrams, tested policies, a threat model, decision records, a migration plan and reference code.

All data is synthetic. The demo organisation, Northstar Retail Group, is invented. This project is not affiliated with any employer or retailer.

## 1. Scope

**In scope:** the eight use cases below, a browser workbench, a local identity lab (Keycloak, OPA, SPIRE, Vault), human approval, and evidence.

**Out of scope:** real identities, production deployment, automatic changes to any system outside the local lab, and claims of compliance or certification.

### Users

| User | Needs to |
|---|---|
| IAM or enterprise architect | Submit requirements, answer questions, review and revise designs |
| Security reviewer | Read findings, approve or reject a specific version |
| IAM engineer | Take policies, configuration and code that already passed tests |
| Platform administrator | Manage users, agent registrations, budgets and limits |
| Auditor | Trace any decision to its evidence, without being able to change anything |

## 2. Use cases

Each use case is complete when its listed outputs exist, validate against their schema, and pass the deterministic checks named here.

| ID | Use case | Lead agents | Main outputs | Deterministic check |
|---|---|---|---|---|
| UC1 | Target-state architecture | 1, 2, 3, 4, 5, 6, 7 | Current-state assumptions, domains, trust boundaries, roadmap | Every requirement links to a design element; diagrams parse |
| UC2 | Passwordless authentication | 2, 1 | Passkey and FIDO2 flows, shared-device pattern, recovery, lost-device handling | Assurance rules: no synced passkey at AAL3, no phishable fallback |
| UC3 | Authorization | 3 | Subject/resource/action model, RBAC and ABAC, Rego, tests | `opa test`, invariant suite, coverage threshold |
| UC4 | Legacy modernization | 7, 2 | Inventory, dependency map, waves, rollback, decommissioning | Wave order respects dependencies; every wave has a rollback |
| UC5 | Non-human and AI-agent identity | 5, 3 | Identity model, delegation, credentials, kill switch | Every agent has an owner, expiry and scope; no shared identity |
| UC6 | Governance and lifecycle | 4, 3 | Joiner/mover/leaver, SCIM, reviews, SoD, orphan detection | Leaver removes all access; SoD rules have tests |
| UC7 | PAM, PKI and machine trust | 6, 5 | JIT access, break-glass, PKI hierarchy, rotation | Lifetimes within limits; break-glass has alerting and review |
| UC8 | Architecture review | 8, plus specialists by topic | Findings, risk rating, missing controls, ADR, remediation | Each finding cites submitted text or a rule |

Agent 8 reviews every use case. Agent 9 runs after approval. Agent 10 prepares the final package.

## 3. Functional requirements

| ID | Requirement | Phase |
|---|---|---|
| FR-01 | Accept a requirement as free text, from a template, or with an attached document | 3 |
| FR-02 | Classify the request into IAM domains and show why each specialist was chosen | 3 |
| FR-03 | Ask for clarification when an essential input is missing, then continue from the same point | 3 |
| FR-04 | Run independent specialists in parallel and show live progress | 3 |
| FR-05 | Validate every agent output against a versioned schema before anything uses it | 3 |
| FR-06 | Link requirements to recommendations, evidence, findings, tests and artifacts | 3 |
| FR-07 | Detect conflicting recommendations and reconcile them, recording the reason | 3 |
| FR-08 | Cite a source for each standards-based claim, or label the claim an assumption | 4 |
| FR-09 | Generate Rego policies and run them on a real OPA engine | 3 |
| FR-10 | Simulate an authorization decision against a candidate or the live policy | 3 |
| FR-11 | Produce a STRIDE threat model and a risk register | 4 |
| FR-12 | Pause for approval tied to one exact artifact version and hash | 3 |
| FR-13 | Generate reference code, Keycloak configuration and Terraform, tested in a sandbox | 6 |
| FR-14 | Demonstrate OIDC, SAML, passkeys, workload identity, PKI and SCIM in the lab | 5 |
| FR-15 | Maintain a registry of AI agents with owner, purpose, scope, expiry and kill switch | 5 |
| FR-16 | Record an append-only audit trail and export it with the package | 2 |
| FR-17 | Provide the dashboard pages described in [ui-design.md](ui-design.md) | 8 |
| FR-18 | Export a package as Markdown and a ZIP with a manifest of hashes | 6 |

## 4. Non-functional requirements

The numbers are design targets. [Test results](security/security-test-results.md) has the measurements.

| ID | Quality | Target |
|---|---|---|
| NFR-01 | Resume | A worker killed mid-run resumes from its last checkpoint without repeating a completed side effect |
| NFR-02 | Bounded execution | Every loop has a retry limit; every run has token, cost and time limits |
| NFR-03 | API latency | p95 under 300 ms for reads, excluding agent work |
| NFR-04 | Authorization latency | p95 under 20 ms per OPA decision on the local stack |
| NFR-05 | Local footprint | The `core` profile fits in 6 GB of memory; `core` plus `lab` in 9 GB |
| NFR-06 | Reproducibility | One documented command starts the base platform; image and package versions are pinned |
| NFR-07 | Accessibility | WCAG 2.2 AA for contrast, keyboard use and status that never relies on colour alone |
| NFR-08 | Provider independence | Changing the LLM provider changes one adapter and no agent code |
| NFR-09 | Testing | Unit tests for every service; integration tests against real containers |

## 5. Security requirements

| ID | Requirement |
|---|---|
| SR-01 | Authorization fails closed. If OPA is unreachable or returns an unexpected answer, access is denied. |
| SR-02 | An LLM never makes, caches or overrides an authorization decision. |
| SR-03 | No agent can approve anything. A person cannot approve a request they submitted or an artifact they edited. |
| SR-04 | Approval names a SHA-256 hash. A changed artifact or an expired approval cannot be promoted. |
| SR-05 | Every tool call passes through the tool gateway: allowlist, OPA check, input validation, audit. |
| SR-06 | Tenant isolation is enforced twice, by OPA in the API and by row-level security in PostgreSQL. |
| SR-07 | Generated code runs only in a throwaway container with no network, no secrets and no root. |
| SR-08 | User text, documents, tool results and generated code are handled as untrusted data. |
| SR-09 | Secrets never appear in the repository, prompts, logs, checkpoints or generated artifacts. |
| SR-10 | Retrieval returns only documents the requesting user may read. |
| SR-11 | Access tokens are validated for issuer, audience, expiry and signature on every call. |
| SR-12 | Audit records cannot be changed by the application, and tampering is detectable. |
| SR-13 | Each autonomous agent in the lab has its own attested identity. None share one. |

## 6. Assumptions

1. Northstar's figures (50,000 workforce identities, 2,000 stores, 10,000 suppliers and partners, 500 applications) describe the scenario. The lab seeds a small representative sample, not 50,000 accounts.
2. The local stack runs one instance of each service. High availability is documented, not demonstrated.
3. Running real agents needs an LLM credential, and usage is billed. Automated tests use recorded or scripted responses and never require one.
4. Outputs are advice for a qualified architect. They do not replace a security assessment.
