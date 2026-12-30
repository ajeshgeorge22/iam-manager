# Implementation roadmap

The plan from before the build. All twelve phases are finished; [Progress](PROGRESS.md) has the result of each. The planned approval stops between phases were dropped at the request of the project owner.

## 1. Changes to the original order

The original plan has all twelve phases. They stay, with three adjustments that bring forward the working slice recommended in the same specification: requirement, supervisor, design and policy agents, real OPA test, human approval, documented result.

| Change | Reason |
|---|---|
| Keycloak and OPA start in Phase 2 | Avoids a temporary login system (TD-02) |
| Phase 3 includes a basic approval gate with hash checks, a minimal sandbox for `opa test`, and a plain request screen | Proves the full path early, when changes are cheap |
| Phase 5 starts with a SPIRE experiment | It is the largest technical uncertainty (TD-05) |

## 2. Phases

| Phase | Outcome | Proof required |
|---|---|---|
| 1 Architecture | Design documents and diagrams | Your approval of this set |
| 2 Foundation | Base platform starts with one command; Keycloak sign-in; roles through OPA; database with tenant isolation; CI | Cross-tenant read fails; OPA outage denies access; wrong audience is rejected |
| 3 Working slice | Supervisor plus agents 1, 2 and 3; clarify; policy generation and tests; approval | A real request reaches approval; tampered artifact refused; worker killed and resumed |
| 4 Domain intelligence | All ten agents, knowledge base, citations, evaluation cases | All eight use cases complete |
| 5 Identity lab | Passkeys, SAML, SCIM lifecycle, SPIRE, Vault, sample apps, AI-agent demo | Real sign-in, OPA decision and workload identity, plus the matching refusals |
| 6 Engineering workbench | Code, Terraform, Keycloak configuration, exports, full sandbox | Generated package passes tests with no network |
| 7 Governance | Full approval rules, expiry, promotion, risk workflow, standards map | Unapproved, modified and expired artifacts cannot be promoted |
| 8 Dashboard | All pages | The full workflow completed in the browser |
| 9 Quality | Evaluation, security tests, load tests | Reproducible results, including failures |
| 10 Operations | Telemetry, Helm, Terraform, recovery guide | Fresh install from the documentation alone |
| 11 Documentation | README, operations guides, sample ADRs | A newcomer can run it |
| 12 Demonstration | Northstar scenario, demos A to C, real screenshots | Script runs from start to finish on the real application |

The interface grows from Phase 2. Phase 8 completes and polishes it instead of starting it.

## 3. Demonstrations

| Demo | Shows | Ready after |
|---|---|---|
| Working slice | Requirement to approved, tested policy | Phase 3 |
| A Passwordless associate | Passkey sign-in, assurance level, session end, recovery design | Phase 5 |
| B Fine-grained authorization | Allowed, denied, cross-region, escalation and SoD cases on real OPA | Phase 5 (core cases in Phase 3) |
| C Autonomous agent | Attestation, short-lived credentials, scoped access, revocation, audit | Phase 5 |
| Northstar end to end | Everything together | Phase 12 |

## 4. Main project risks

| Risk | Response |
|---|---|
| Not enough disk or memory on the development machine | Free space before Phase 2; use profiles; run Kubernetes work in CI or elsewhere |
| SPIRE attestation fails under Docker Desktop | Early experiment with two fallback plans |
| Preview features in Keycloak change | Switches, supported fallbacks, pinned version |
| LLM cost during development | Scripted client for tests, per-run limits, small live test set |
| Scope larger than the time available | Every phase leaves something demonstrable; Phase 3 and Demo C matter most for a portfolio |
