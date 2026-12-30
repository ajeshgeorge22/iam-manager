# Containers, data and API

## Containers

<!-- diagram: 02-container -->
```mermaid
flowchart TB
  user(["Architect, reviewer, auditor"])
  subgraph edge["Edge zone"]
    web["Web app and BFF<br/>Next.js, TypeScript<br/>holds tokens server side"]
  end
  subgraph app["Application zone"]
    api["API service<br/>FastAPI<br/>policy enforcement point"]
    worker["Agent worker<br/>LangGraph supervisor and specialists"]
    gw["Tool gateway<br/>allowlist, OPA check, audit"]
  end
  subgraph data["Data zone"]
    pg[("PostgreSQL + pgvector<br/>app, checkpoints, knowledge, audit")]
    redis[("Redis<br/>job queue, rate limits, live events")]
  end
  subgraph ctrl["Control zone - deterministic"]
    kc["Keycloak"]
    opa["OPA<br/>live policy bundle"]
    promo["Promotion service<br/>re-checks hash and approval"]
  end
  subgraph sbx["Sandbox zone - no network"]
    runner["Sandbox runner<br/>only holder of container API access"]
    jobs["Throwaway job containers<br/>opa test, pytest, terraform validate"]
  end
  llm["LLM provider API"]
  user --> web
  web -->|"bearer token"| api
  web -->|OIDC code + PKCE| kc
  api --> pg
  api --> redis
  api -->|authorize| opa
  redis --> worker
  worker --> pg
  worker -->|every tool call| gw
  worker -->|via LLM adapter| llm
  gw -->|authorize| opa
  gw --> pg
  gw -->|signed job spec| runner
  runner --> jobs
  api -->|approved version| promo
  promo -->|signed bundle| opa
  promo --> pg
```
<!-- /diagram -->

| Container | Job | Holds secrets for |
|---|---|---|
| Web and BFF | User interface; keeps tokens on the server and gives the browser only an HttpOnly cookie | OIDC client |
| API | Validates tokens, asks OPA, reads and writes data, streams progress | Database (restricted role) |
| Agent worker | Runs the LangGraph workflow | LLM provider, database (restricted role) |
| Tool gateway | The only route from an agent to a tool; a module inside the worker with its own OPA check | None passed to agents |
| Sandbox runner | Starts and destroys job containers from fixed templates | Container API only |
| Promotion service | Re-checks hash and approval, then publishes a signed policy bundle | Bundle signing key |

The API, worker and promotion service share one Python codebase but run as separate processes with separate database roles. That keeps the signing key and the LLM key away from the internet-facing process.

## Integration contracts

| From | To | Contract | If it fails |
|---|---|---|---|
| BFF | Keycloak | OIDC authorization code with PKCE | Sign-in unavailable |
| API | Keycloak | JWKS, cached with a time limit | Reject tokens signed by unknown keys |
| API, gateway, lab apps | OPA | `POST /v1/data/...` with versioned input schema | Deny and alert |
| Worker | LLM provider | `LLMClient` adapter returning a validated Pydantic object | Bounded retry, then escalate |
| Gateway | Sandbox runner | Signed job spec naming a fixed template | Job marked failed; workflow does not proceed |
| Inventory agent | SPIRE | Workload API over a local socket | No identity, no access |
| Workload | Vault | JWT auth using a SPIFFE JWT-SVID | No secret issued |
| Lifecycle service | Keycloak | SCIM 2.0 | Retry queue, reconciliation report |
| Promotion service | OPA | Signed bundle | OPA keeps the last valid bundle |

## API

All paths start with `/api/v1`. Every endpoint except health requires a token and an OPA decision. Errors use RFC 9457 problem details.

**From the original specification:** `POST` and `GET /architecture/requests`; `GET /architecture/requests/{id}` and its `/agents`, `/design`, `/security`, `/risks`, `/decisions`; `POST` on `/approve`, `/reject`, `/revise`; `POST /policies/validate` and `/policies/simulate`; `GET /agents/registry`, `/audit/events`, `/health`.

**Added, because the specified workflow cannot run without them:**

| Endpoint | Why |
|---|---|
| `POST /architecture/requests/{id}/clarifications` | The workflow asks questions, so users need a way to answer |
| `GET /architecture/requests/{id}/events` | Live progress by server-sent events |
| `POST /architecture/requests/{id}/cancel` | Stop a run that is spending money |
| `GET /architecture/requests/{id}/artifacts` and `GET /artifacts/{id}/versions/{n}` | Reviewers must read the exact version they approve |
| `POST /artifacts/{id}/versions/{n}/promote` | Promotion is a separate, separately approved action |
| `POST /agents/registry` and `POST /agents/registry/{id}/revoke` | Registration and the kill switch |

`/approve` requires the artifact version **and the hash the reviewer saw**. A mismatch returns 409.

## Repository

```
backend/src/iam_architect/
  api/            routes, sign-in, error format
  agents/         registry of the ten specialists and their prompts
  graph/          workflow: state, nodes, routing
  llm/            scripted model, Claude adapter
  tools/          tool gateway, sandbox client
  promoter/       the only process that can sign and publish a policy
  schemas/        data contracts shared by agents and API
  validators/     conflicts, traceability, diagrams, wave order
  knowledge/      search with permission filter
  core/ db/ governance/
backend/tests/    unit, integration, evaluation runner, load test, demo data
frontend/         Next.js application
policies/
  platform/       who may do what in this application
  design_rules/   checks on generated designs
  invariants/     human-written tests for every candidate policy
  retail/         Northstar baseline policy
lab/              SPIRE configuration and the sample services
sandbox/          runner and job image
knowledge/        source summaries and invented reference designs
evals/            evaluation cases
e2e/              browser tests, screenshots, demo video
infra/            Keycloak, PostgreSQL, observability, Helm, Terraform
scripts/          start command, failure drills, diagram check
docs/
```

Tables, tenant isolation and versioning are in [Data architecture](data-architecture.md).
