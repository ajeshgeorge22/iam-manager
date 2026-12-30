# Authorization architecture

<!-- diagram: 07-authorization-decision -->
```mermaid
flowchart TB
  r(["API request"]) --> t{"Token valid?<br/>issuer, audience, expiry, signature"}
  t -->|no| d401["401"]
  t -->|yes| ctx["Build input<br/>subject, action, resource, context"]
  ctx --> q{"OPA reachable<br/>and answer well formed?"}
  q -->|no| dfail["403 - fail closed, alert"]
  q -->|yes| sod{"SoD or explicit deny?"}
  sod -->|yes| deny["403 with reason code"]
  sod -->|no| role{"Role grants action?<br/>RBAC"}
  role -->|no| deny
  role -->|yes| attr{"Tenant, store, region, owner<br/>and context match? ABAC"}
  attr -->|no| deny
  attr -->|yes| agent{"Caller is an AI agent?"}
  agent -->|no| allow["Allow"]
  agent -->|yes| del{"Registered, not revoked,<br/>inside delegated scope?"}
  del -->|no| deny
  del -->|yes| allow
  allow & deny & dfail --> log[("Decision log<br/>policy version, input digest, result")]
```
<!-- /diagram -->

OPA is used in three separate ways:

1. **Live decisions** for the platform's own API and the lab applications.
2. **Candidate policy tests** in the sandbox, isolated from the live instance.
3. **Design rules**: Rego that inspects the structured design itself, for example "an AAL3 flow may not use a synced passkey" or "every agent has an owner and expiry".

The third use matters most to the project's credibility. It turns architecture standards into checks that give the same answer every time.

## Who may do what in this application

Users sign in through Keycloak using the authorization code flow with PKCE. There is no separate password system.

| Role | Submit | Review findings | Approve | Promote | Manage agents | Read audit |
|---|---|---|---|---|---|---|
| Architect | Yes | Own requests | No | No | Propose | Own requests |
| Security reviewer | No | Yes | Yes | No | Approve | Tenant |
| Release manager | No | Yes | No | Yes | No | Tenant |
| Platform administrator | No | No | No | No | Revoke | Tenant |
| Auditor | No | Read | No | No | Read | Tenant |

OPA evaluates these rules. A person can hold several roles, but separation of duties applies per artifact: the requester or anyone who edited a version cannot approve it, and the approver cannot promote it.
