# Architecture

One identity fabric with separate domains for workforce, customers, suppliers and partners, workloads and AI agents. Each domain signs in differently, and every request reaches the same policy decision point.

## Recommendations

### ARC-1 Keep customer, workforce, partner and workload identities in separate domains.

A compromise or configuration error in one population then does not reach the others.

Answers: BR-01, BR-02, BR-06, BR-07. Evidence: NORTHSTAR-REF.

### ARC-2 Send every access decision to a central policy decision point with enforcement next to each resource.

Separating decision from enforcement makes rules testable and consistent.

Answers: BR-04, BR-06, TR-01, TR-03. Evidence: NIST-800-207.

### ARC-3 Deliver in overlapping stages that each reduce risk by themselves.

A single cut-over across this many locations could not be rolled back.

Answers: BR-01, BR-05, TR-03. Evidence: NORTHSTAR-REF.

### ARC-4 Keep identity records and logs in the region where they were collected, and share only pseudonymous identifiers between regions.

Central policy still works, because decisions need attributes from one region at a time.

Answers: BR-08. Evidence: NORTHSTAR-REF.

## Target state

```mermaid
flowchart LR
  d0["Workforce"] --> idp0["Workforce identity provider"] --> api
  d1["Customers"] --> idp1["Customer identity provider"] --> api
  d2["Suppliers and partners"] --> idp2["Their own provider through a federation broker"] --> api
  d3["Workloads and AI agents"] --> idp3["SPIFFE workload identity issuer"] --> api
  api["APIs and applications"] --> pdp{{"Policy decision point"}}
  pdp --> log[("Decision log")]
```

## Risks

| title | impact | likelihood | mitigation |
|---|---|---|---|
| The identity provider becomes a single point of failure | high | low | Run it in two regions, test failover, keep break-glass accounts |

## Domains

| name | assurance | directory | population | identity provider |
|---|---|---|---|---|
| Workforce | AAL2, AAL3 for administrators | Cloud directory fed by HR | 50,000 associates across 2,000 locations | Workforce identity provider |
| Customers | AAL1 to browse, AAL2 to pay or change details | Separate customer directory | Online and in-store customers | Customer identity provider |
| Suppliers and partners | Set in the federation agreement | Sponsored guest records | 10,000 organisations | Their own provider through a federation broker |
| Workloads and AI agents | Attested, short-lived credentials | Agent registry with a named owner | All software identities | SPIFFE workload identity issuer |

## Roadmap

| name | outcomes | quarters | depends on | start quarter |
|---|---|---|---|---|
| Foundation | Authoritative source agreed; Workforce provider live; Decision logging on | 2 |  | 1 |
| Passwordless workforce | Administrators first, then stores; Passwords removed from primary sign-in | 3 | Foundation | 2 |
| Central authorization | Priority APIs use the policy decision point | 4 | Foundation | 3 |
| Workload and agent identity | Agent registry; Stored service credentials retired | 4 | Central authorization | 4 |
| Legacy retirement | LDAP and custom sessions switched off | 6 | Passwordless workforce | 5 |

## Decisions

| key | value | reason |
|---|---|---|
| access_token_minutes | 10 | Balances revocation speed against load on the provider. |

## Principles

- Verify every request; network location grants nothing
- One authoritative source for each identity
- Short-lived, audience-bound credentials
- Central policy, local enforcement
- People approve security-sensitive changes

## Assumptions

- HR data is accurate enough to be the workforce source
- Stores keep working if the wide-area network fails for short periods

## Current state

- Several directories hold overlapping accounts (assumed)
- Applications make their own access decisions (assumed)
- LDAP and SAML applications remain in service

## Open questions

- Which regions have data residency rules?

## Trust boundaries

| name | control | crossing |
|---|---|---|
| Device to identity provider | Phishing-resistant authenticator and device signal | Sign-in |
| Application to API | Issuer, audience, expiry and policy check | Access token |
| Partner to enterprise | Signed metadata, sponsored guest record, limited scope | Federated assertion |
| Workload to workload | Attested identity and explicit policy | Mutual TLS or JWT-SVID |

## Federation patterns

- OIDC with PKCE for new applications
- SAML through the broker until retired
- Inbound partner federation with just-in-time guest records
