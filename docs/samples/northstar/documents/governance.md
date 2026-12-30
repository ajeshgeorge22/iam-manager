# Governance

Access follows employment. HR events drive provisioning by SCIM, movers lose old access first, and leavers lose everything within 15 minutes.

## Recommendations

### GOV-1 Let HR events create, change and remove access automatically through SCIM.

Manual tickets leave access in place after people move or leave.

Answers: BR-03. Evidence: SCIM.

### GOV-2 Remove old access before granting new access when someone moves.

Adding first creates a window in which conflicting duties are held together.

Answers: BR-03. Evidence: NORTHSTAR-REF.

### GOV-3 Review high-risk access more often than ordinary access.

Reviewing everything at once leads to approval without reading.

Answers: BR-03, BR-04. Evidence: NIST-CSF-2.

## Identity lifecycle

```mermaid
flowchart LR
  hr[("HR events")] --> j["Joiner"] & m["Mover"] & l["Leaver"]
  j & m --> s{"SoD check"} --> p["Provision by SCIM"]
  l --> d["Disable, end sessions, reassign agents"]
  p & d --> a[("Evidence")]
```

## Risks

| title | impact | likelihood | mitigation |
|---|---|---|---|
| Late HR data leaves a former associate with access | high | medium | Urgent leaver route for managers, plus daily reconciliation |

## Reviews

| scope | reviewer | frequency |
|---|---|---|
| Privileged access | Security | Every month |
| Store manager access | Regional director | Every quarter |
| AI agent permissions | Agent owner and security | Every quarter |

## Lifecycle

| event | steps | trigger | target minutes |
|---|---|---|---|
| joiner | Create the identity; Grant birthright access from job and store; Issue the badge with a witness | HR start date | 60 |
| mover | Remove access tied to the old job; Check separation of duties; Grant access for the new job | Job, store or region change | 60 |
| leaver | Disable the account; End sessions and revoke credentials; Reassign or suspend AI agents the person owned; Record the evidence | HR end date or urgent notice | 15 |

## Sod rules

| name | exception | conflicting |
|---|---|---|
| Order creation and approval | None | order.create; order.approve |
| User administration and audit | Time-limited, approved by security | account administration; audit review |

## Assumptions

- HR can send events within minutes

## Scim mappings

| source | target |
|---|---|
| employee.id | externalId |
| employee.job_code | groups |
| employee.store | store attribute |

## Open questions

- Who sponsors supplier staff when a buyer leaves?

## Orphan handling

- Compare application accounts with HR every day
- Disable accounts with no matching person
- Investigate before deletion

## Leaver sla minutes

15

## Authoritative sources

- HR system for associates
- Supplier management for partner staff
- Agent registry for AI agents
