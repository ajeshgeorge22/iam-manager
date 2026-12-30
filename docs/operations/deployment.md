# Deployment to a shared environment

[infra/helm](../../infra/helm/iam-architect) has a Kubernetes chart and [infra/terraform](../../infra/terraform/main.tf) configures an existing Keycloak. Both were checked with their own validators. **Neither has been installed on a real cluster.** The chart expects these from you:

- PostgreSQL 17 with pgvector, Redis, Keycloak over HTTPS, and an ingress with a certificate.
- One Kubernetes Secret for each service, as listed in [values.yaml](../../infra/helm/iam-architect/values.yaml). Create them with your secret manager.
- A bundle signing key: `openssl genrsa -out private.pem 3072`, then `openssl rsa -in private.pem -pubout`. Prefer a key service or HSM.
- A sandbox. The local one needs the Docker socket, so the chart does not deploy it. Use gVisor or microVMs on separate nodes. Without a sandbox the workflow stops safely and nothing can be approved.

Before real use, also work through [Limitations](../limitations.md).

## What an organisation must decide first

| Topic | Needed before real use |
|---|---|
| Identity provider | An OIDC provider with PKCE, exact redirect addresses, roles from the directory, an `org` claim and passkeys. See [main.tf](../../infra/terraform/main.tf). |
| Security review | Independent assessment and penetration test of the platform, the sandbox and the promotion service |
| Data protection | Decide which designs may be entered, where the model provider processes text, and how long data is kept. No automatic deletion was built. |
| High availability | API, web, worker and OPA can run several times. The promotion service runs once by design. PostgreSQL, Redis and Keycloak need their own redundant setup. None of this was tested under failure of a machine. |
| Disaster recovery | Set recovery time and data loss targets, then rehearse the [restore](backup-recovery.md) |
| Secrets | A managed secret store or workload identity in place of generated passwords. The signing key belongs in an HSM or key service. |
| Ownership | Name an owner for the platform, the policies, the invariants, the agent registry and the knowledge sources |
| Monitoring and incidents | Connect the alerts to an on-call team. Write runbooks for a leaked key, a wrong live policy and a broken audit chain. |
| Licences | Vault uses the Business Source License. Check it, or use OpenBao. Grafana and Tempo use AGPL. |
| Outstanding risks | [Threat model](../security/threat-model.md#5-risks-that-remain) and [Limitations](../limitations.md) |
