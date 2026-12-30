# System context

## The rule everything follows

**Agents propose. Deterministic tools verify. People approve. Identity platforms enforce.**

| Responsibility | Owner | Never done by |
|---|---|---|
| Understand requirements, draft designs and policies | LLM agents | - |
| Decide an access request | OPA | LLM agents |
| Authenticate people | Keycloak | The application |
| Issue workload identity | SPIRE | The application |
| Issue secrets and certificates | Vault | LLM agents |
| Check policies, schemas and design rules | OPA, Pydantic, sandbox tests | LLM agents |
| Approve a change | An authorized person | Any agent, or the requester |
| Put an approved change into effect | Promotion service | Agents or the API directly |

## Context

<!-- diagram: 01-system-context -->
```mermaid
flowchart TB
  arch["IAM / enterprise architect<br/>submits requirements"]
  sec["Security reviewer<br/>approves or rejects"]
  aud["Auditor<br/>reads evidence"]
  subgraph sys["IAM Architect AI"]
    plat["Architecture workbench<br/>agents propose, tools verify, humans approve"]
  end
  llm["LLM provider API<br/>optional, off by default"]
  subgraph lab["Local IAM lab - synthetic Northstar Retail Group"]
    kc["Keycloak<br/>authenticates users"]
    opa["OPA<br/>decides authorization"]
    spire["SPIRE<br/>issues workload identity"]
    vault["Vault<br/>secrets and PKI"]
    apps["Sample apps and AI agent"]
  end
  arch -->|HTTPS| plat
  sec -->|HTTPS| plat
  aud -->|HTTPS, read only| plat
  plat -->|"redacted prompts, TLS"| llm
  plat -->|OIDC login| kc
  plat -->|authorization queries| opa
  plat -->|"approved artifacts only"| lab
  apps --> kc
  apps --> opa
  apps --> spire
  apps --> vault
```
<!-- /diagram -->
