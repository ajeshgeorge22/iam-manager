# Architecture decision records

Decisions about this platform that are hard to reverse. Technology choices with alternatives are in [Technology decisions](../technology-decisions.md). Records that the agents write for a customer design appear inside that design.

| No. | Decision |
|---|---|
| [001](001-people-approve-tools-verify.md) | Agents propose, tools verify, people approve |
| [002](002-approval-names-a-hash.md) | An approval names one version and its hash |
| [003](003-separate-promotion-service.md) | Only a separate service can publish a policy |
| [004](004-human-written-invariants.md) | Generated policies must pass tests that people wrote |
| [005](005-attested-agent-identity.md) | Autonomous agents get attested identities, not secrets |
| [006](006-scripted-model.md) | A scripted model is the default |
| [007](007-sandbox-on-kubernetes.md) | On Kubernetes, generated code runs in pods on gVisor |
| [008](008-signed-audit-anchors.md) | Signed anchors protect the audit trail from its own database |
