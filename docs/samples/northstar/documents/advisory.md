# Advisory

Decision records, neutral option scores and measures of success. The scores are illustrative and need real evaluation.

## Recommendations

### ADV-1 Measure current values before setting contractual targets.

Most baselines are unknown, so improvement cannot yet be claimed.

Answers: BR-01. Evidence: NIST-CSF-2.

## Kpis

| name | target | baseline | data source |
|---|---|---|---|
| Phishing-resistant sign-ins | 95% of workforce | Unknown; measure first | Identity provider events |
| Time to remove a leaver's access | 15 minutes for 99% | Unknown; measure first | Provisioning log |
| Decisions made by central policy | 80% of priority APIs | Assumed near zero | OPA decision logs |
| Standing privileged accounts | Break-glass only | Unknown; measure first | Privileged access system |
| Agents with an owner and expiry | 100% | Unknown; measure first | Agent registry |

## Options

| note | score | option | criterion |
|---|---|---|---|
| The vendor runs it | 5 | Managed identity service | Operating effort |
| Depends on the vendor's roadmap | 2 | Managed identity service | Control and portability |
| Varies; verify for each vendor | 3 | Managed identity service | Workload identity support |
| Needs a skilled team at all hours | 2 | Self-hosted open source | Operating effort |
| Standard protocols and full configuration | 5 | Self-hosted open source | Control and portability |
| Works with SPIFFE; some features are in preview | 4 | Self-hosted open source | Workload identity support |

## Decision records

| title | number | context | decision | alternatives | consequences |
|---|---|---|---|---|---|
| Use FIDO2 credentials that travel with the associate | 1 | Shared tills cannot hold personal passkeys. | Issue FIDO2 badges with a PIN. | Passkeys on personal phones; One-time codes | Badge logistics become a support process. |
| Decide access centrally with OPA | 2 | Each application makes its own access decisions today. | Use one policy engine with enforcement in each service. | Rules inside each application; Identity provider roles only | OPA must run close to services and be highly available. |
| Give every AI agent an attested identity | 3 | Agents often share a service account. | Issue SPIFFE identities and keep an owner registry. | Shared service accounts; Long-lived API keys | Agents must run where they can be attested. |
| Remove standing administrator access | 4 | Permanent privilege is the most valuable target. | Use approved elevation of 60 minutes or less. | Permanent accounts with monitoring | Approvers must be reachable at all hours. |
| Retire LDAP last | 5 | Several systems still bind to the directory. | Migrate in dependency order with side-by-side sign-in. | Single cut-over | Two sign-in systems run for a time. |
| Drive access from HR events | 6 | Tickets leave access behind. | Provision and remove access by SCIM. | Manual tickets; Nightly batch | HR data quality becomes a security concern. |
| Set access token minutes to 5 | 7 | Specialists proposed different values. | The stricter value applies to everyone. architecture proposed 10, nonhuman proposed 5. |  | Applications must refresh tokens more often. |

## Engineering standards

- Validate issuer, audience, expiry and signature on every call
- Deny when the policy decision is unavailable
- Never store a long-lived credential when a workload identity is possible
- Every policy change ships with tests that must be refused
