# IAM Architect AI

Describe an identity and access management need in plain language. Specialist AI agents draft the architecture, deterministic tools test it, people approve it, and real identity software enforces it.

![Dashboard with agents, tool gateway and open decisions](docs/assets/screenshots/dashboard.png)

**[Watch the walkthrough](docs/assets/demo/walkthrough.mp4)** · [Demo script](docs/demo-script.md) · [Limitations](docs/limitations.md)

> **What is real here.** Sign-in, passkeys, policy engine, sandbox, workload identity, short-lived credentials, approvals and the audit trail run on real software. **The agents' text is prepared**, because no language model is connected by default. The company, Northstar Retail Group, and all data are invented.

## The problem

Large organisations need one consistent answer to many identity questions: how people on shared devices sign in without passwords, who may do what in which API, how access ends when someone leaves, and how to give autonomous AI agents an identity that can be limited and stopped. Such designs take weeks, and their quality depends on who wrote them.

AI can shorten the drafting. It must not become the authority. This project shows one way to separate the two:

**Agents propose. Deterministic tools verify. People approve. Identity platforms enforce.**

## What it does

| Step | What happens | Who or what decides |
|---|---|---|
| 1 | A supervisor splits the requirement and picks specialists | Agent |
| 2 | Up to seven design specialists work in parallel and cite sources | Agent |
| 3 | Schemas, design rules, 25 human-written policy tests on OPA | Code |
| 4 | A security reviewer approves one exact version by its hash | Person |
| 5 | Reference code is written and tested in a container without network | Agent, then code |
| 6 | A different person promotes the policy. A separate service checks everything again and signs it. | Person, then code |
| 7 | The sample services enforce it | OPA |

## Screenshots

All pictures show the running application.

| | |
|---|---|
| ![New request](docs/assets/screenshots/request-new.png) Submitting a requirement | ![Workflow](docs/assets/screenshots/request.png) Workflow with a corrected policy |
| ![Agent runs](docs/assets/screenshots/monitoring.png) Specialists working in parallel | ![Target architecture](docs/assets/screenshots/design.png) Target architecture |
| ![Passwordless design](docs/assets/screenshots/design-passwordless.png) Passwordless design | ![Agent identity design](docs/assets/screenshots/design-agent-identity.png) Identity of AI agents |
| ![Generated policy](docs/assets/screenshots/policy-code.png) Generated policy | ![Simulator](docs/assets/screenshots/policies.png) Asking the live policy |
| ![Security review](docs/assets/screenshots/security.png) Security review | ![Approval](docs/assets/screenshots/approvals.png) Approval of one exact version |
| ![Terraform](docs/assets/screenshots/implementation.png) Tested Terraform and code | ![Test results](docs/assets/screenshots/test-results.png) Test results |
| ![Roadmap](docs/assets/screenshots/roadmap.png) Migration roadmap | ![Identity lab](docs/assets/screenshots/lab.png) Identity lab |
| ![Agent registry](docs/assets/screenshots/registry.png) Registry with a stop button | ![Audit trail](docs/assets/screenshots/audit.png) Audit trail |
| ![Store portal](docs/assets/screenshots/store-portal.png) Passkey sign-in at the store portal | ![Grafana](docs/assets/screenshots/grafana.png) Operations in Grafana |

## Quick start

You need Docker with about 8 GB of memory, Python 3.12 and about 15 GB of free disk space.

```
python scripts/dev.py up --lab --observe
python scripts/dev.py demo
python scripts/dev.py users
```

The first command builds and starts everything and creates random local passwords. The second fills the platform by running real workflows. The third prints the sample people and their password. Then open http://localhost:3000.

Without `--lab --observe` only the core platform starts. More in the [installation guide](docs/operations/installation.md).

## Architecture

<!-- Same source as docs/diagrams/03-supervisor-agents.mmd -->
```mermaid
flowchart TB
  req(["Requirement"]) --> sup["IAM Supervisor<br/>classify, decompose, route, gate"]
  subgraph design["Design specialists - run in parallel"]
    a1["1 Enterprise IAM architecture"]
    a2["2 Authentication and federation"]
    a3["3 Authorization and policy"]
    a4["4 Identity governance"]
    a5["5 Non-human and AI-agent identity"]
    a6["6 PAM, PKI and machine trust"]
    a7["7 Modernization and migration"]
  end
  sup --> a1 & a2 & a3 & a4 & a5 & a6 & a7
  a1 & a2 & a3 & a4 & a5 & a6 & a7 --> syn["Aggregate and synthesize"]
  syn --> a8["8 Security and governance review"]
  a8 --> val{{"Deterministic validators<br/>schema, design rules, opa test"}}
  val --> hum[/"Human approval"/]
  hum --> a9["9 Engineering and implementation"]
  a9 --> sbx{{"Sandbox tests"}}
  sbx --> a10["10 Advisory and standards<br/>ADRs, KPIs, roadmap"]
  a10 --> out(["Architecture package"])
```

| Agent | Drafts |
|---|---|
| 1 Enterprise architecture | Target state, domains, trust boundaries |
| 2 Authentication | Passkeys, federation, recovery, sessions |
| 3 Authorization | Roles, attributes, Rego policy |
| 4 Identity governance | Joiner, mover, leaver, reviews, separation of duties |
| 5 AI-agent and workload identity | Identity, owner, scope, way to stop |
| 6 PAM and PKI | Just-in-time access, break-glass, certificates |
| 7 Modernization | Dependencies, waves, rollback |
| 8 Security review | Findings, STRIDE threats, risks |
| 9 Engineering | Code, Terraform, Keycloak configuration |
| 10 Advisory | Decision records, options, measures of success |

**Built with** LangGraph, FastAPI, Pydantic, PostgreSQL with pgvector, Redis, Next.js, OPA, Keycloak, SPIRE, Vault, OpenTelemetry, Prometheus and Grafana. The reasons are in [Technology decisions](docs/technology-decisions.md).

Diagrams: [context](docs/architecture/system-context.md) · [containers](docs/architecture/container-architecture.md) · [workflow](docs/architecture/agent-orchestration.md) · [reference architecture](docs/architecture/iam-reference-architecture.md) · [authentication](docs/architecture/authentication-flows.md) · [authorization](docs/architecture/authorization-architecture.md) · [agent identity](docs/architecture/agent-identity.md) · [deployment](docs/architecture/deployment-architecture.md)

## Security

- No agent has a tool to approve, publish, deploy or read a secret. Every tool call is decided by OPA.
- If OPA is unreachable, everything is refused.
- Tenants are separated by policy and by row-level security in the database.
- Only the promotion service can sign a policy, after reading approvals, hashes and expiry again.
- The browser never receives a token.
- Audit records form a hash chain without gaps in the numbering. Its end is signed every hour and kept outside the database.
- On Kubernetes, services talk over TLS, generated code runs on gVisor, and unsafe settings are refused at start.

Details: [controls](docs/security/security-controls.md) · [trust boundaries](docs/security/trust-boundaries.md) · [threat model](docs/security/threat-model.md) · [standards mapping](docs/security/standards-mapping.md)

## Results

Measured on one laptop on 30 December 2026. Full list and method: [Test results](docs/security/security-test-results.md).

| Check | Result |
|---|---|
| Backend, identity, isolation, operations, workflow and lab tests | 114 of 114 |
| OPA policy tests | 53 of 53 |
| Failure drills: worker killed, OPA off, changed policy, expired approval, changed audit record | 7 of 7 |
| Browser journey, passkeys, accessibility rules on 12 pages | 56 of 56 |
| Production chart on two Kubernetes nodes: network, sandbox escape, lost machine, restore | 30 of 30 |
| Evaluation, one case for each use case | 8 of 8 |
| Read response time, 8 callers, 95th percentile | 80 to 206 ms |
| Authorization decision, 95th percentile | 7 to 13 ms with 4 callers, about 50 ms while several workflows run |

The evaluation shows that the workflow and its controls work. It says nothing about the quality of a live model.

## Try these requests

- "Design a phishing-resistant passwordless sign-in for retail associates using shared devices, personal mobile devices and corporate workstations."
- "Design an authorization framework for enterprise APIs using RBAC, ABAC, least privilege and separation of duties."
- "Plan the migration of legacy applications that use LDAP, SAML and custom sessions to a modern hybrid identity platform."
- "Secure our AI agents please." The supervisor asks a question first.

A complete exported result is in [docs/samples/northstar](docs/samples/northstar).

## API

Every endpoint is under `/api/v1` and needs a token. The description is in [openapi.json](docs/api/openapi.json), an overview in [Containers, data and API](docs/architecture/container-architecture.md#api).

## Operate and govern

[Installation](docs/operations/installation.md) · [Deployment](docs/operations/deployment.md) · [Troubleshooting](docs/operations/troubleshooting.md) · [Runbooks](docs/operations/runbooks.md) · [Backup](docs/operations/backup-recovery.md) · [Approval workflow](docs/governance/approval-workflow.md) · [Review process](docs/governance/architecture-review-process.md) · [Risk register](docs/governance/risk-register.md) · [Decision records](docs/adr/README.md)

## Limitations and next steps

The most important [limitations](docs/limitations.md): no live model was used, so the quality of the advice is unknown. The production chart was tested on a cluster on one laptop, not in a cloud. CI has never run on GitHub, and no independent security test took place. The list [Before real use](docs/operations/deployment.md#7-before-real-use) names what only the adopting organisation can do.

Next: connect and evaluate a live model, and show delegation from a person to an agent with token exchange.

## Disclaimer

An independent portfolio project with an invented company and synthetic data, not affiliated with any employer or retailer. It is not certified, makes no claim of compliance, and must not handle real identities without an independent security assessment, penetration test and approval by the deploying organisation.

## License

[MIT](LICENSE). Copyright (c) 2026 Ajesh George. The software that this project downloads and runs keeps its own licences.
