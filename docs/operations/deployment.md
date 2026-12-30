# Deployment on Kubernetes

For the team that installs the platform for real use. For one developer machine, see [Installation](installation.md).

The [Helm chart](../../infra/helm/iam-architect) was installed on a two-node Kubernetes test cluster, and attacked and broken there on purpose. The results are in [Test results](../security/security-test-results.md#kubernetes). It has not been installed in a cloud, and no live language model has been used. Section 7 lists what must happen before real identities or designs are entered.

## 1. What you need

| Part | Requirement |
|---|---|
| Kubernetes | 1.30 or later with a network plugin that enforces NetworkPolicy, at least two nodes, and a metrics server for automatic scaling |
| cert-manager | Issues the certificates for traffic between the services |
| gVisor | A RuntimeClass named `gvisor`. Generated code runs there with a kernel of its own. Another name goes in `sandbox.runtimeClass`. |
| PostgreSQL 17 with pgvector | TLS with a certificate that names the host. Use a service with a standby and point-in-time recovery. |
| Redis 7 | TLS and a password. If it is lost, people sign in again and no work is lost. |
| Identity provider | OIDC over HTTPS with PKCE. Keycloak was tested. |
| Ingress with a certificate | The only entry from outside |
| Prometheus operator | Optional, for `monitoring.enabled` |

## 2. Identity provider

[main.tf](../../infra/terraform/main.tf) sets up an existing Keycloak: the realm, five roles, the web client, and the client that only checks whether an agent's owner still has an account. It was applied to an empty Keycloak 26.8 over HTTPS. A second run changed nothing, and the checking client could read people but not change them. The test cluster imports the [realm file](../../infra/keycloak/northstar-realm.json) instead.

People and roles come from your directory. Each access token needs the audience `iam-architect-api`, the roles, and a claim `org` with a name from `organizations`. Require passkeys for security reviewers and release managers, because these two release policies.

## 3. Database

`database-logins` in the `ops` image creates one login for each service, so that no running service owns tables or can skip row-level security. Run it as an administrator before the first installation. Run it again to change passwords.

It needs `PGHOST`, `PGUSER`, `PGPASSWORD`, `PGSSLMODE=verify-full`, `PGSSLROOTCERT`, and a password for each login: `DB_OWNER_PASSWORD`, `DB_API_PASSWORD`, `DB_WORKER_PASSWORD`, `DB_PROMOTER_PASSWORD`, `DB_MAINTENANCE_PASSWORD`, `DB_BACKUP_PASSWORD`. With `DB_KEYCLOAK_PASSWORD` it also creates a database for Keycloak. A complete job is in the function `dependencies` of [cluster.py](../../scripts/cluster.py).

## 4. Secrets

Create these in your secret manager and sync them to the namespace. The chart never contains a secret. Random values need at least 32 characters, for example from `openssl rand -hex 24`.

| Kubernetes Secret | Keys |
|---|---|
| `iam-architect-api` | `DATABASE_URL` (iam_api), `REDIS_URL`, `SANDBOX_KEY`, `PROMOTER_KEY` |
| `iam-architect-worker` | `DATABASE_URL` and `CHECKPOINT_URL` (iam_worker), `REDIS_URL`, `SANDBOX_KEY`, `ANTHROPIC_API_KEY` |
| `iam-architect-promoter` | `DATABASE_URL` (iam_promoter), `REDIS_URL`, `PROMOTER_KEY` |
| `iam-architect-web` | `REDIS_URL` with database `/1`, `WEB_CLIENT_SECRET`, `SESSION_KEY` |
| `iam-architect-sandbox` | `SANDBOX_KEY` |
| `iam-architect-migrate` | `DATABASE_URL` and `CHECKPOINT_URL` (iam_owner) |
| `iam-architect-maintenance` | `DATABASE_URL` (iam_maintenance), `DIRECTORY_CLIENT_SECRET` |
| `iam-architect-backup` | `PGPASSWORD` (iam_backup) |
| `iam-architect-signing` | `private.pem`, RSA: `openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072` |
| `iam-architect-anchor` | `private.pem`, Ed25519: `openssl genpkey -algorithm ed25519` |

The addresses have these forms. The production settings refuse weaker ones.

```
DATABASE_URL    postgresql+psycopg://iam_api:PASSWORD@HOST:5432/iam?sslmode=verify-full&sslrootcert=/etc/iam/ca/extra.crt
CHECKPOINT_URL  postgresql://iam_worker:PASSWORD@HOST:5432/iam?sslmode=verify-full&sslrootcert=/etc/iam/ca/extra.crt&options=-csearch_path%3Dgraph
REDIS_URL       rediss://:PASSWORD@HOST:6379/0?ssl_ca_certs=/etc/iam/ca/extra.crt
```

`/etc/iam/ca/extra.crt` is the certificate authority in the Secret named by `trustedCa.secret`. The web application takes `REDIS_URL` without the part after `?`.

Create a key pair for backups with `age-keygen`. The public half goes in `backup.recipient`. Keep the private half outside the cluster: without it no backup can be read.

## 5. Install

Put your values in a file. [values.yaml](../../infra/helm/iam-architect/values.yaml) explains every setting. These have no usable default:

| Value | Content |
|---|---|
| `images.*.repository` and `digest` | Your registry. The digest makes sure that exactly the scanned image runs. |
| `publicUrl`, `oidc`, `ingress` | Public addresses |
| `organizations`, `policyOwner` | Your organisations, and the one that owns the live policy |
| `bundlePublicKey` | Public half of the signing key: `openssl pkey -in private.pem -pubout` |
| `backup.host`, `backup.recipient` | Database host and the age public key |
| `networkPolicy.dependencies` | Where PostgreSQL, Redis and the identity provider are |
| `networkPolicy.apiServer.cidrs` | Addresses of the control plane. Only the sandbox runner may reach them. |

```
kubectl create namespace iam
kubectl label namespace iam pod-security.kubernetes.io/enforce=restricted
helm upgrade --install iam infra/helm/iam-architect -n iam -f production.yaml --timeout 8m
kubectl -n iam rollout status deploy/api
```

**Do not use `helm --wait`.** On many clusters the volumes for backups and anchors appear only when their first job runs, and Helm would wait for them until it gives up.

A migration job runs before each update. Services then change one copy at a time.

Afterwards start each regular job once, and look at its result:

```
kubectl -n iam create job first-backup --from=cronjob/backup
kubectl -n iam create job first-anchor --from=cronjob/anchor
kubectl -n iam create job first-directory --from=cronjob/directory
```

## 6. Try it first

`python scripts/cluster.py up` builds a two-node cluster in Docker with everything above and installs the chart. `python scripts/cluster_checks.py` then checks it. It needs about 6 GB of memory. `down` removes everything.

## 7. Before real use

Nobody can do these for you, and no test in this repository replaces them.

| Topic | Needed | Usually decided by |
|---|---|---|
| Quality of the advice | Connect a live model and evaluate it with cases that people of your organisation labelled. **It was never measured.** | Lead architect |
| Independent test | Penetration test of the application, the sandbox and the promotion service | Security |
| Data protection | Which designs may be entered, where the model provider processes text, how long data is kept (`maintenance.retention.days`, 730 by default) | Data protection |
| Recovery | Targets for recovery time and data loss, a copy of the backups in another location, and a rehearsed [restore](backup-recovery.md) | Platform operations |
| Alerts | Connect Prometheus to the people on call. The [runbooks](runbooks.md) are written. | Platform operations |
| Signing key | An HSM or key service instead of a Kubernetes Secret. The promotion service would need a small change for that. | Platform operations |
| Owners | One person each for the platform, the policies, the invariants, the agent registry and the knowledge sources | Security governance |
| Accessibility | A test with a screen reader | Product owner |
| Licences | The local identity lab uses Vault (Business Source License) and the local monitoring uses Grafana and Tempo (AGPL). The chart installs none of them. | Legal |
| Outstanding risks | Accept or reduce those in the [risk register](../governance/risk-register.md) and in [Limitations](../limitations.md) | Security governance |

## 8. Update and go back

1. Read the change, then build and scan: `python scripts/scan_images.py --build`. Install on the test cluster.
2. Start a backup, wait for its result, then run `helm upgrade` with the new digests.
3. To go back: `helm rollback iam -n iam`. The database keeps its new structure. If a release notes that its migration cannot be used by the old version, restore the backup instead.
4. Do not rename a node of the workflow while runs are paused. Paused runs refer to nodes by name.

Certificates between the services renew themselves and are read again without a restart. Changed Secrets need a restart: `kubectl -n iam rollout restart deploy/NAME`.
