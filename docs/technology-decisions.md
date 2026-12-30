# Technology decisions

Versions and feature status were checked on 30 December 2026 against the linked sources. Exact versions are pinned in `compose.yaml` and the lock files.

**Result after building:** section 5 lists where the finished project differs from these decisions.

## 1. Summary

| Area | Choice | Version seen | Main reason |
|---|---|---|---|
| Orchestration | LangGraph | 1.3.6 | Typed state, parallel fan-out, durable pause and resume |
| LLM | Claude through the official SDK, with a scripted stand-in as the default | `claude-opus-5-6` | Structured output; provider choice stays open |
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Python 3.12.10 installed | Specified; one schema language across agents and API |
| Data | PostgreSQL with pgvector, Redis | 17, 7.4 | Specified; row-level security |
| Web | Next.js, TypeScript, Tailwind, React Flow, Mermaid | Next.js 16 | Specified; the server side holds tokens |
| Identity provider | Keycloak | 26.8 line | OIDC, SAML, passkeys and SCIM all supported |
| Policy | OPA | 1.23 line | Deterministic, testable policy |
| Workload identity | SPIRE | 1.17.0 newest; start with 1.16.1 | See TD-05 |
| Secrets and PKI | Vault Community | 2.x | Specified; see TD-04 for limits |
| Telemetry | OpenTelemetry, Tempo, Prometheus, Grafana | See `compose.yaml` | See TD-07 |

## 2. Decisions

### TD-01 LangGraph for workflow, provider SDK for model calls

LangChain's model wrappers adjust requests by model name, and a release that does not recognise a new model can send settings the model rejects, such as a forced tool call. A thin adapter over the official SDK avoids that and gives direct access to the stop reason, which the safety rules depend on.

*Cost:* we maintain about one small module per provider.

### TD-02 Keycloak and OPA from Phase 2, not Phase 5

The original plan adds Keycloak in Phase 5, but Phase 2 needs sign-in and roles. Building a temporary password system would create security code that is later thrown away. Phase 2 therefore uses Keycloak and OPA for the platform itself. Phase 5 adds the passkey, SAML, SCIM and workload demonstrations.

*Cost:* a heavier Phase 2 stack, by roughly 1 GB of memory.

### TD-03 Supported Keycloak features first, preview features by switch

| Feature | Status in Keycloak | Use here |
|---|---|---|
| Passkeys, SCIM API, standard token exchange v2, federated client authentication, DPoP | Supported | Default |
| SPIFFE trust relationship provider | Preview | Switchable; fallback is signed JWT client authentication (`private_key_jwt`) |
| Token-exchange delegation (`act` and `may_act`) | Preview | Switchable; fallback is standard exchange with narrowed audience and scope, plus agent identity from the registry |

The delegation feature was introduced as preview with AI agents as a stated purpose, so it is worth demonstrating. It must not be the only way the demo works.

The fallback is weaker: without `act`, the token does not name the agent, so that link exists only in the registry and audit log.

Sources: [Keycloak features](https://www.keycloak.org/server/features), [Keycloak 26.8.0](https://www.keycloak.org/2026/10/keycloak-2680-released.html), [token exchange](https://www.keycloak.org/securing-apps/token-exchange)

### TD-04 Vault with JWT authentication

Vault's dedicated SPIFFE authentication method [requires Enterprise](https://developer.hashicorp.com/vault/docs/auth/spiffe). Workloads will use the JWT method instead, with SPIRE's OIDC discovery provider publishing the keys.

Vault Community uses the Business Source License, which matters to anyone offering it as a competing service. OpenBao is the MPL-licensed fork. The lab uses only features common to both and keeps the image configurable, but OpenBao is not tested unless requested.

### TD-05 Prove SPIRE on Docker Desktop before building on it

This is the largest technical uncertainty in the project. [SPIRE 1.16.0](https://github.com/spiffe/spire/releases) removed a fallback the Docker attestor used to find container ids, because it could be forged. Whether attestation works under Docker Desktop and WSL2 without it is unconfirmed.

1. Phase 5 starts with a short experiment: attest two containers and prove that a third is refused.
2. If it fails, run the agent inside a WSL2 Linux distribution with its own Docker engine, or in a small local Kubernetes cluster.
3. Do not solve it by using an older release that relies on the forgeable method.

SPIRE 1.17.0, released on 21 December 2026, also changed the default signing key to P-384, so JWT-SVIDs use ES384. Every verifier must accept that, or the key type must be set explicitly. The lab will set it explicitly.

### TD-06 Sandbox as a separate service

The worker never touches the container API, because that access equals root on the host. Alternatives considered:

| Option | Why not |
|---|---|
| Run generated code in the worker | Unacceptable: exposes the LLM key and database |
| Provider-hosted code execution | No OPA or Terraform templates under our control; sends artifacts out |
| gVisor or microVMs | Stronger, but not practical on Windows with Docker Desktop. The Kubernetes chart uses gVisor. |

### TD-07 Langfuse is optional

Langfuse's [Compose guide](https://langfuse.com/self-hosting/deployment/docker-compose.md) recommends 16 GiB of memory and 100 GiB of disk. The development machine has 15.7 GB of memory in total. Runs, tokens and cost are stored in PostgreSQL and exported through OpenTelemetry, which Langfuse can also receive.

### TD-08 Local embeddings

Anthropic does not offer an embeddings API. A small open model running in the worker avoids a second paid provider and keeps documents local. Combined with full-text search, it is sufficient for a small standards library.

### TD-09 MCP at the edge, not inside

Specialists run in the same process as the tool gateway, so placing MCP between them would add a network hop without adding security. In Phase 6 the gateway also offers its read-only tools as an MCP server with OAuth, so outside assistants can use them under the same OPA checks.

### TD-10 Server-sent events for live progress

Progress flows one way, from server to browser. Server-sent events are simpler than WebSockets and reconnect automatically.

## 3. Development machine at the start

Measured on 30 December 2026:

| Resource | Found | Effect |
|---|---|---|
| Memory | 15.7 GB, 8 logical processors | Use Compose profiles; do not run everything at once |
| Free disk | C: 12.6 GB, D: 11 GB | **Too little.** Plan for about 25 GB before Phase 2 for images, packages, volumes and build cache |
| Docker | 29.10.2 installed, not running | Docker Desktop must be started for Phase 2 |
| Python, Node.js, Git | 3.12.10, 26.15.1, 2.47.0 | Ready |
| OPA, Terraform, Helm, Vault, pnpm, uv, GitHub CLI | Not installed | OPA, Vault and Terraform run from containers; the others are optional |

Docker Desktop normally stores images on C:, and its disk image location can be moved in settings.

## 4. Results of the open questions

| Question | Answer |
|---|---|
| Does SPIRE container attestation work on Docker Desktop (TD-05)? | Yes, with SPIRE 1.16.1. A registered container gets its identity and the same image without registration is refused. The fallback plans were not needed. |
| Is Keycloak's SCIM API usable? | Yes. It must be switched on for the realm, and tokens need the SCIM address as audience and the scope `kc-admin-api`. |
| Can a workload sign in to Keycloak without a secret? | Yes, with a signed JWT from SPIRE. The preview feature for SPIFFE was not needed. |
| Does everything fit in memory? | About 3.2 GB for core, lab and observability together |

## 5. Differences from the plan

| Planned | Built | Reason |
|---|---|---|
| Live Claude calls | Scripted model by default. The Claude adapter exists, untested against the live service. | No API credential was available |
| OpenAI adapter (Phase 4) | Not built | Untestable without a credential, so it would have been a claim without proof |
| Token exchange with `act` (TD-03) | Not built | Preview feature; the agent acts under its own identity |
| MCP server at the gateway (TD-09) | Not built | No use in the demonstrations |
| Langfuse (TD-07) | Not included | Memory; traces go to Tempo |
| shadcn/ui | A small set of own components | Fewer dependencies |

## 6. Other references

[NIST SP 800-63B-4, assurance levels](https://pages.nist.gov/800-63-4/sp800-63b/aal/) · [NIST SP 800-63B-4, syncable authenticators](https://pages.nist.gov/800-63-4/sp800-63b/syncable/) · [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) · [Report of lost approvals after a node rename](https://hackernoon.com/agent-graph-engineering-part-7-why-langgraph-interrupt-can-fail-silently-in-production) · [OWASP LLM Top 10 2026](https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/) · [OWASP Agentic Top 10 2026](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/)
