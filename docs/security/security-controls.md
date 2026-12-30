# Security controls

## AI guardrails

| Guardrail | How it is enforced |
|---|---|
| Prompt injection | Assumed to succeed sometimes. Untrusted text is marked as data, but the real protection is that agents have no dangerous tools. |
| Tool allowlist | The gateway holds a fixed role-to-tool map, confirmed by OPA with the user, tenant and request |
| Tool arguments | Strict schemas; identifiers must belong to the current request |
| Self-approval | No approval tool exists; the API accepts approvals only from human sessions |
| Supervisor bypass | The supervisor uses the same gateway, with fewer tools than most specialists |
| Output checks | Schema, domain rules and policy tests before use; generated HTML and Mermaid are sanitized before display |
| Sensitive data | Secret and personal-data scanning on input, before prompts and on artifacts |
| Cost and rate | Per-run budget, per-user and per-tenant limits, a cancel button |
| Failure | Any unavailable check blocks progress |

### Testing AI-written policies

If one model writes both a policy and its tests, the two can share the same mistake. Every candidate policy must therefore also pass an **invariant suite written by people**, which agents cannot edit:

- Default is deny, including for empty or malformed input.
- No access across tenants or regions.
- An AI agent never exceeds its registered delegation, and a revoked agent gets nothing.
- No role can grant itself more access.
- SoD conflicts are denied even when each role alone would allow the action.

### Sandbox

Job containers run without a network, as a non-root user, with a read-only filesystem, all Linux capabilities dropped, Docker's default seccomp profile, limits on CPU, memory, processes and time, and only the job's own files mounted.

Access to the container API amounts to root on the host. Only the sandbox runner has it, and it accepts fixed templates rather than commands. A container is still a weaker boundary than a virtual machine, so gVisor or microVMs are the documented recommendation for any shared deployment.

## Secrets and keys

| Item | Local lab | Production guidance |
|---|---|---|
| Service credentials | Generated at first start into git-ignored files | Workload identity plus a managed vault |
| LLM key | Environment variable for the worker only | Workload federation or a vault |
| Bundle signing key | Generated locally, readable only by the promotion service | HSM or cloud KMS |
| Lab certificate authority | Created by Vault, short-lived | Offline root, separate issuing authorities |

Secret scanning is part of the CI workflow.

## Audit

Each event records actor, action, target, decision, trace id, time, and the hash of the previous event. Every organisation counts its own records without gaps, so a removed record is noticed. The application's database role can insert audit rows but not update or delete them.

The hash chain makes tampering detectable, not impossible: a database administrator could rewrite the entire chain. Production needs the latest hash copied regularly to separate write-once storage.

Approvals are described in [Approval workflow](../governance/approval-workflow.md), the origin of the controls in [Standards mapping](standards-mapping.md), and the proof in [Security test results](security-test-results.md).
