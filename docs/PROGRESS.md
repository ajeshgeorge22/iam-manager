# Progress

All twelve phases were worked through on 30 December 2026. "Differences" lists what was planned and not built.

| Phase | Result | Proof |
|---|---|---|
| 1 Architecture | Design documents and 12 diagrams, updated after the build | `scripts/sync_diagrams.py --check` |
| 2 Foundation | One start command, Keycloak sign-in, roles in OPA, tenant isolation, audit trail | `test_identity.py`, `test_isolation.py` |
| 3 Working slice | Supervisor, specialists, clarification, policy tests, approval, resume | `test_workflow.py`, drill `worker` |
| 4 Domain intelligence | All ten agents, knowledge base with citations, eight evaluation cases | `run_evals.py` |
| 5 Identity lab | Passkeys, SAML, SCIM lifecycle, SPIRE, Vault, sample services | Demos A to C, `test_lab.py` |
| 6 Engineering | Policy, service, Terraform and Keycloak client, tested in the sandbox; export | `test_export_matches_its_manifest` |
| 7 Governance | Two decisions, hashes, expiry, signed promotion, agent registry | Drills `tamper`, `expired` |
| 8 Dashboard | Twelve pages, dark and light, desktop and phone | `e2e/pages.mjs`, `e2e/platform.mjs` |
| 9 Quality | Evaluation, load, failure drills, security scans | [Test results](security/security-test-results.md) |
| 10 Operations | Metrics, traces, alerts, dashboard, Helm chart, Terraform, CI workflow | [Test results](security/security-test-results.md) |
| 11 Documentation | README, guides, decision records, samples | Link check |
| 12 Demonstration | Northstar data, screenshots and video from the running application | `e2e/screenshots.mjs`, `e2e/video.mjs` |
| After the build: production readiness | See the next section | `cluster_checks.py`, `scan_images.py`, `test_production.py`, `test_operations.py` |

## Production readiness

Added after the first release. What remains for the adopting organisation is in the [deployment guide](operations/deployment.md#7-before-real-use).

| Before | Now |
|---|---|
| Unsafe settings were only described | With `ENVIRONMENT=production` a service refuses to start with them |
| Plain HTTP between services | TLS with certificates that renew without a restart |
| No sandbox on Kubernetes | Job pods on gVisor in a closed namespace |
| No deletion of old data | Retention job with its own restricted database role |
| Audit trail unprotected against a database administrator | Signed anchors every hour, outside the database |
| Agents kept running after their owner left | Suspended within 15 minutes |
| Backup described as two commands | Encrypted nightly backup, with a rehearsed restore |
| Package versions pinned, not verified | Lock files with hashes, images pinned by digest, every image scanned |
| Chart and Terraform only validated | Chart installed and tested on a two-node cluster, Terraform applied to an empty Keycloak |

## Differences

- No live model was used, because no API credential was available. The agents use prepared text.
- Not built: OpenAI adapter, MCP server, Langfuse, token exchange for delegation.
- Never run for real: CI and release workflows on GitHub, any cloud.

## Found and fixed while testing

| Problem | Fix |
|---|---|
| A person's very first page could fail, because parallel calls each tried to create the account | A lock for each person, with a test that fails without it |
| Audit numbers had gaps, because organisations shared one counter. An auditor could take them for deleted records. | Each organisation counts its own records, and verification reports a missing number |
| Dashboard and approvals were slower than 300 ms under load | Shorter queries, account data cached for 60 seconds |
| An agent's token also had an audience it did not need | Narrow scope for every client |
| On Kubernetes, the sandbox runner could reach the internet and the database | Network rules for each service, and a test that tries it |
| After an update, both copies of a service could run on the same machine | Only the new copies are counted when they are spread |
| The certificate and login tests of the lab were skipped silently when the lab was broken | They now fail |

## Next

1. Connect a live model, then evaluate it with labelled cases.
2. Run CI on GitHub and install the chart in your own environment.
3. Work through the list [Before real use](operations/deployment.md#7-before-real-use).
