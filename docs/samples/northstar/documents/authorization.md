# Authorization

Roles grant the action, attributes limit where it applies, and explicit denials always win. Associates see their own store, managers their region, suppliers their own orders and agents only what they were delegated.

## Recommendations

### AZN-1 Combine roles for the action with attributes for the scope.

Roles alone would need one role per store. Attributes alone are hard to review.

Answers: TR-01, TR-03. Evidence: OPA.

### AZN-2 Make explicit denials win over any grant.

Separation of duties and revocation must hold even when another role would allow the action.

Answers: BR-03, BR-04, TR-01. Evidence: OPA.

### AZN-3 Treat an unavailable or malformed decision as a denial.

Failing open would turn an outage into an access breach.

Answers: BR-04, TR-01, TR-03. Evidence: OPA.

## Authorization decision

```mermaid
flowchart LR
  r["Request"] --> e["Enforcement point"] --> p{{"Policy decision point"}}
  p --> a["Attributes and registry"]
  p -->|allow| s["Service"]
  p -->|deny with reason| x["403"]
  p --> l[("Decision log")]
```

## Risks

| title | impact | likelihood | mitigation |
|---|---|---|---|
| Stale attributes grant access after a transfer | high | medium | Update on the mover event and keep tokens short-lived |

## Roles

| name | description | permissions |
|---|---|---|
| store_associate | Works in one store | inventory.read |
| store_manager | Runs stores in one region | inventory.read; inventory.adjust; report.read; order.create |
| finance_approver | Approves orders created by others | order.approve |
| supplier | External company user | order.read |
| privileged_admin | Changes store systems under a change ticket | config.change |

## Policy id

northstar-generated-v2

## Attributes

| name | source | used for |
|---|---|---|
| subject.store and subject.region | HR through provisioning | Limiting where a role applies |
| subject.assurance | acr claim from the identity provider | Requiring AAL3 for administrators |
| context.managed_device | Device management | Protecting stock and configuration changes |
| agent.scopes and agent.status | Agent registry | Delegated limits and immediate shutdown |

## Assumptions

- Region and store attributes are kept current by provisioning

## Change note

Store managers are now limited to their own region, after the cross-region invariant failed.

## Enforcement points

- API gateway for coarse checks
- Each service for resource-level checks
- Database row security as the final layer
