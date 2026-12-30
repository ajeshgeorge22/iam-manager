# Standards mapping

Which published guidance shaped which control, and what proves that the control works in this project.

**This is not a claim of compliance.** Many requirements of these documents concern processes, people and buildings that software cannot show. "Test" names an automated check in this repository.

| Guidance | Topic | What this project does | Evidence |
|---|---|---|---|
| NIST SP 800-63B-4 | Phishing resistance, AAL | Passkey required for store data. Design rules DR01 to DR04 refuse synced passkeys at AAL3, phishable fallbacks, personal passkeys on shared devices and sessions that are too long. | Demo A; policy tests of the design rules |
| NIST SP 800-63B-4 | Account recovery | A design without a recovery path is reported (DR06) | Policy tests |
| NIST SP 800-207 | Decide per request | The API, the tool gateway and the inventory service ask OPA for every action | Demo B; drill "opa" |
| NIST CSF 2.0 | Govern, Identify, Protect, Detect, Respond, Recover | Findings and roadmap items use these functions | Design output |
| RFC 9700 | OAuth security | Authorization code with PKCE, exact redirect addresses, password grant disabled, narrow audience. Rule DR05 refuses outdated flows in designs. | `test_identity.py`, policy tests |
| RFC 9470 | Step-up authentication | The store portal asks for `phishing_resistant` when the session is weaker | Demo A |
| RFC 7523 | Client assertion | The agent signs in to Keycloak with a SPIFFE JWT, not a stored secret | Demo C |
| RFC 7643, 7644 | SCIM | Joiner, mover and leaver change accounts through Keycloak's SCIM API | Lifecycle demo |
| SAML 2.0 | Federation | Signature, audience, time, `InResponseTo` and replay checks in the supplier portal | `test_lab.py` |
| W3C WebAuthn Level 3 | Passkeys | Origin binding and user verification | Demo A |
| SPIFFE | Workload identity | One identity per attested container, short-lived documents | Demo C |
| OWASP Top 10 for LLM Applications 2026 | AI risks | See the [threat model](threat-model.md#4-owasp-coverage) | Threat model, column "Proof" |
| OWASP Top 10 for Agentic Applications 2026 | Agent risks | Tool allowlist, separate identities, revocation, human decisions | Threat model, column "Proof" |
| ISO/IEC 27001:2022 | Themes only: access control, privileged access, logging, segregation of duties | See the [governance guide](../governance/approval-workflow.md) | - |
| WCAG 2.2 AA | Accessibility | All pages, both themes, desktop and phone width | `e2e/pages.mjs`; automatic rules find only part of all problems |

## Outside the reach of this software

Identity proofing, help-desk procedures, device management, key ceremonies, physical security, supplier contracts, incident response, retention rules and privacy assessment.
