# Pam Pki

No standing administrator access. Elevation is approved, time-limited and recorded. Workload certificates live for hours and renew themselves.

## Recommendations

### PAM-1 Replace standing administrator accounts with approved elevation of 60 minutes or less.

A stolen administrator session is then worth little.

Answers: BR-03, BR-04. Evidence: NORTHSTAR-REF.

### PAM-2 Issue workload certificates that last one hour and renew automatically.

Short lifetimes reduce dependence on revocation, which often fails quietly.

Answers: TR-03. Evidence: SPIFFE.

### PAM-3 Keep two monitored break-glass accounts outside normal sign-in.

They are needed when the identity provider itself is down.

Answers: BR-04. Evidence: NORTHSTAR-REF.

## Just-in-time elevation

```mermaid
flowchart LR
  a["Administrator"] -->|AAL3 and ticket| r["Elevation request"] --> o{"Owner approves?"}
  o -->|yes| j["Access for 60 minutes"] --> e["Automatic removal"]
  o -->|no| x["Denied"]
  j --> l[("Session record")]
```

## Jit

approver: System owner; a second person for production; conditions: AAL3 sign-in; Managed device; Open change ticket; max_minutes: 60

## Risks

| title | impact | likelihood | mitigation |
|---|---|---|---|
| Break-glass accounts are used for convenience | high | medium | Alert on every use and review within a day |

## Secrets

- Prefer workload identity to stored secrets
- Issue database credentials on demand with a one-hour life
- Rotate anything that must be stored and alert on its use

## Assumptions

- A hardware security module or cloud key service is available for the issuing authority

## Break glass

storage: Hardware keys in two separate safes; accounts: 2; alerting: True; review_hours: 24

## Certificates

| kind | name | renewal | ttl hours |
|---|---|---|---|
| root | Offline root | Key ceremony with two custodians | 87600 |
| issuing | Issuing authority | Planned overlap of 90 days | 8760 |
| workload | Workload identity | Automatic at half of its lifetime | 1 |
| server | Internal server | Automatic at two thirds of its lifetime | 720 |
