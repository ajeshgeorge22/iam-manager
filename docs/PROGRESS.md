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
| 10 Operations | Metrics, traces, alerts, dashboard, Helm chart, Terraform, CI workflow | Validators only for chart, Terraform and CI |
| 11 Documentation | README, guides, decision records, samples | Link check |
| 12 Demonstration | Northstar data, screenshots and video from the running application | `e2e/screenshots.mjs`, `e2e/video.mjs` |

## Differences

- No live model was used, because no API credential was available. The agents use prepared text.
- Not built: OpenAI adapter, MCP server, Langfuse, token exchange for delegation, automatic deletion of old data.
- Never run for real: Helm chart, Terraform for a shared environment, CI on GitHub.

## Found and fixed while testing

| Problem | Fix |
|---|---|
| A person's very first page could fail, because parallel calls each tried to create the account | A lock for each person, with a test that fails without it |
| Audit numbers had gaps, because organisations shared one counter. An auditor could take them for deleted records. | Each organisation counts its own records, and verification reports a missing number |
| Dashboard and approvals were slower than 300 ms under load | Shorter queries, account data cached for 60 seconds |
| An agent's token also had an audience it did not need | Narrow scope for every client |

## Next

1. Connect a live model, then evaluate it with labelled cases.
2. Install the chart on a test cluster and run CI.
3. Work through [Limitations](limitations.md) before any shared use.
