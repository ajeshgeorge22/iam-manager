# Sample review reports

Two real results of the running platform, from the demonstration data. The company is invented and the text comes from the scripted model.

## 1. Approved: enterprise-wide architecture for Northstar

The complete export is in [samples/northstar](../samples/northstar). It contains what an architecture board would receive:

| File | Contents |
|---|---|
| [manifest.json](../samples/northstar/manifest.json) | Versions, SHA-256 hashes, decision, approver and comment |
| [architecture.md](../samples/northstar/documents/architecture.md) | Target state, recommendations with sources |
| [security.md](../samples/northstar/documents/security.md) | Findings, STRIDE threats, risks and controls |
| [authorization.md](../samples/northstar/documents/authorization.md) | Roles, attributes, policy tests |
| [nonhuman.md](../samples/northstar/documents/nonhuman.md) | Identity of AI agents and workloads |
| [modernization.md](../samples/northstar/documents/modernization.md) | Migration waves with rollback |
| [advisory.md](../samples/northstar/documents/advisory.md) | Decision records and measures of success |
| [implementation](../samples/northstar/implementation) | The tested policy, sample service, Terraform and Keycloak client |

## 2. Rejected: login review

| | |
|---|---|
| Request | "Review our login design: store associates use passwords with SMS codes as a fallback on shared devices, and administrators use the same method." |
| Found by a rule | DR02, a phishable fallback. The first proposal was blocked and redesigned. |
| Decision of the security reviewer | Rejected |
| Reason | "Administrators must not share the associates' method. Submit a separate design for administrators." |

It shows why a person decides: the redesign passed all automatic checks, but did not fit the need.
