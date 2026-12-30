# Security

No blocking problem found. The remaining findings need an owner before rollout.

## Recommendations

### SEC-1 Test recovery and revocation before the first pilot.

They are used rarely and matter most when something has gone wrong.

Answers: BR-01. Evidence: assumption.

## Risks

| title | impact | likelihood | mitigation |
|---|---|---|---|
| A fake sign-in page captures credentials | high | high | Origin-bound FIDO2 credentials with no phishable fallback |
| A stolen access token is replayed | high | medium | Five-minute tokens, audience check, proof of possession for high-risk APIs |
| Account recovery bypasses strong sign-in | high | medium | Witnessed recovery, alerts and a waiting period |
| The policy decision point is unavailable | high | low | Local replicas; deny when no decision is available |
| An administrator hides their actions | high | low | Append-only audit kept outside their control |
| A document tricks an AI agent into misusing its access | high | high | Narrow tools, input marked as data, approval for high-impact actions |

## Threats

| key | title | impact | stride | boundary | likelihood | mitigation |
|---|---|---|---|---|---|---|
| T-1 | A fake sign-in page captures credentials | high | Spoofing | Device to identity provider | high | Origin-bound FIDO2 credentials with no phishable fallback |
| T-2 | A stolen access token is replayed | high | Spoofing | Application to API | medium | Five-minute tokens, audience check, proof of possession for high-risk APIs |
| T-3 | Account recovery bypasses strong sign-in | high | Elevation of privilege | Help desk | medium | Witnessed recovery, alerts and a waiting period |
| T-4 | The policy decision point is unavailable | high | Denial of service | Application to API | low | Local replicas; deny when no decision is available |
| T-5 | An administrator hides their actions | high | Repudiation | Administration | low | Append-only audit kept outside their control |
| T-6 | A document tricks an AI agent into misusing its access | high | Tampering | Agent to tool | high | Narrow tools, input marked as data, approval for high-impact actions |
| T-7 | One workload pretends to be another | high | Spoofing | Workload to workload | low | Attestation by the platform, not by a stored secret |
| T-8 | Weak legacy sign-in is used to reach new systems | high | Elevation of privilege | Broker | medium | Carry the original assurance level and require step-up |
| T-9 | A former associate keeps access | high | Elevation of privilege | Provisioning | medium | Leaver events within 15 minutes and daily reconciliation |

## Verdict

pass with conditions

## Controls

| status | control | reference |
|---|---|---|
| designed | Phishing-resistant sign-in | NIST SP 800-63B-4 |
| designed | Separate decision and enforcement | NIST SP 800-207 |
| designed | Authorization code with PKCE | RFC 9700 |
| designed | Automated provisioning and removal | SCIM 2.0, NIST CSF 2.0 PR.AA |
| designed | Limited agent permissions | OWASP Agentic ASI03 |
| needs organisation | Identity proofing | NIST SP 800-63A-4 |
| needs organisation | Incident response | NIST CSF 2.0 RS |

## Findings

| key | title | detail | source | blocking | severity | affected agent | recommendation |
|---|---|---|---|---|---|---|---|
| F-1 | Recovery depends on store managers following a process | Software cannot prove that a witness was present. | reviewer | False | high | authentication | Audit a sample of recoveries every month. |
| F-2 | Access depends on correct store and region data | A late transfer record leaves access to the old store. | reviewer | False | high | authorization | Reconcile attributes with HR every day and alert on differences. |
| F-3 | Approvers must be reachable for elevation | Slow approval pushes people towards break-glass accounts. | reviewer | False | medium | pam_pki | Name deputies and measure approval time. |
| F-4 | Leaver events depend on timely HR data | Access stays open until HR records the end date. | reviewer | False | high | governance | Give managers an urgent leaver route. |
| F-5 | Prompt injection cannot be fully prevented | An agent can misuse access that it legitimately holds. | reviewer | False | high | nonhuman | Require a person for actions that spend money or change data. |
| F-6 | The application inventory is an example | Unknown LDAP clients may exist. | reviewer | False | medium | modernization | Log directory queries before planning retirement. |
