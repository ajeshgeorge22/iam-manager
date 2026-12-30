# Nonhuman

Each of the agents get individual, attested identities with a named owner, narrow scope and expiry. None share an identity, and one switch stops any of them.

## Recommendations

### NHI-1 Give every agent its own attested workload identity and forbid shared service accounts.

A shared identity makes it impossible to limit, trace or stop one agent.

Answers: TR-02, TR-03. Evidence: SPIFFE.

### NHI-2 Check the agent registry on every decision, not only when a token is issued.

Revocation then takes effect on the next request instead of at token expiry.

Answers: TR-02. Evidence: OWASP-ASI.

### NHI-3 Use token exchange so that delegated work names both the person and the agent.

Impersonation hides who acted.

Answers: BR-01, BR-03, BR-06, TR-01, TR-02, TR-03. Evidence: RFC-8693.

## How an agent gets access

```mermaid
flowchart LR
  a["AI agent"] -->|attestation| s["Workload identity issuer"]
  a -->|JWT-SVID| i["Identity provider"]
  i -->|short-lived token| a
  a --> api["API"] --> p{{"Policy decision point"}}
  p --> r[("Agent registry")]
```

## Risks

| title | impact | likelihood | mitigation |
|---|---|---|---|
| An agent is tricked into misusing access it legitimately has | high | high | Narrow scope, approval for high-impact actions, anomaly alerts |

## Decisions

| key | value | reason |
|---|---|---|
| access_token_minutes | 5 | Limits the use of a stolen agent token. |

## Assumptions

- Agents run in containers that can be attested

## Kill switch

- Setting the registry status to revoked denies the next request
- Deleting the workload entry stops new credentials
- Existing tokens expire within five minutes
- An owner leaving suspends the agent

## Audit fields

- agent identity
- person represented
- action and resource
- policy version
- decision and reason
- trace id

## Agent classes

| name | allowed | purpose | credential | delegation | owner role | shared identity | identity pattern | credential ttl minutes |
|---|---|---|---|---|---|---|---|---|
| Stock replenishment agent | inventory.read for assigned stores | Reads stock and proposes orders | Attested SVID exchanged for a short-lived access token | Token names the person and the agent | Regional inventory lead | False | spiffe://northstar.example/agent/<name> | 5 |
| Customer support assistant | order.read for that customer | Answers order questions | Attested SVID exchanged for a short-lived access token | Acts only for the signed-in customer | Customer service lead | False | spiffe://northstar.example/agent/<name> | 5 |
| Internal service | Named routes only | Calls other services | X.509 SVID for mutual TLS | None | Service team lead | False | spiffe://northstar.example/service/<name> | 60 |

## Open questions

- Which agents may act with no person present?

## Token exchange

- The agent proves its identity with an attested JWT-SVID
- The identity provider issues a token for one audience and scope
- For delegated work the token names the person as subject and the agent as actor
