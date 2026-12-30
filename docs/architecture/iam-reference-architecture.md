# IAM reference architecture

## Target state

The pattern the agents start from. A generated design adapts it to the request.

<!-- diagram: 05-iam-target-state -->
```mermaid
flowchart TB
  subgraph pop["Identity populations"]
    wf["Workforce<br/>corporate, store, supply chain"]
    cu["Customers"]
    pa["Suppliers and partners"]
    nh["Workloads and AI agents"]
  end
  subgraph gov["Identity governance"]
    hr["HR source of truth"]
    iga["Lifecycle, access reviews, SoD"]
  end
  subgraph authn["Authentication and federation"]
    wfidp["Workforce identity provider"]
    ciam["Customer identity provider"]
    fed["Partner federation broker<br/>OIDC, SAML"]
    spire["Workload identity issuer<br/>SPIFFE"]
  end
  subgraph authz["Authorization"]
    pap["Policy authoring and approval"]
    pdp["Policy decision points<br/>OPA"]
  end
  subgraph priv["Privileged access and trust"]
    pam["JIT elevation, break-glass"]
    pki["PKI and secrets"]
  end
  subgraph res["Resources"]
    api["APIs and gateways"]
    saas["SaaS and modern apps"]
    leg["Legacy LDAP and SAML apps<br/>behind coexistence proxy"]
    infra["Cloud and data platforms"]
  end
  hr --> iga
  iga -->|SCIM| wfidp
  iga -->|SCIM| saas
  wf --> wfidp
  cu --> ciam
  pa --> fed
  nh --> spire
  wfidp & ciam & fed & spire -->|"short-lived, audience-bound credentials"| api
  wfidp --> saas
  wfidp --> leg
  pap -->|signed bundles| pdp
  api -->|decision request| pdp
  wf -->|admins only| pam --> infra
  pki --> spire
  pki --> pam
```
<!-- /diagram -->

## Identity governance

Access follows employment. A mover loses old access before gaining new access, and a leaver's AI agents should be reassigned or suspended with their account (in the lab this step is manual).

<!-- diagram: 09-identity-governance-lifecycle -->
```mermaid
flowchart TB
  hr[("HR feed<br/>authoritative source")] --> ev{"Event type"}
  ev -->|joiner| j["Create identity<br/>birthright access from role"]
  ev -->|mover| m["Recalculate access<br/>remove old before adding new"]
  ev -->|leaver| l["Disable, end sessions,<br/>revoke tokens and credentials"]
  j & m --> sod{"SoD conflict?"}
  sod -->|yes| ex["Exception review<br/>owner, reason, expiry"]
  sod -->|no| prov["Provision by SCIM"]
  ex -->|approved| prov
  ex -->|declined| stop["Not granted"]
  l --> own["Reassign or suspend<br/>AI agents this person owned"]
  prov --> kc["Keycloak and apps"]
  l --> kc
  kc --> recon["Reconcile accounts with HR"]
  recon -->|no matching person| orphan["Orphan account<br/>disable and investigate"]
  kc --> cert["Periodic access review"]
  cert -->|keep| kc
  cert -->|revoke| l2["Remove entitlement"] --> kc
  prov & own & orphan & l2 & stop --> aud[("Audit evidence")]
```
<!-- /diagram -->
