# Threat model

**Scope:** the IAM Architect AI platform and local lab. Threat models for customer designs are produced by the platform itself.
**Method:** STRIDE by trust boundary, plus the OWASP lists for LLM and agentic applications.
**Status:** December 2026. The controls are built. "Proof" names the automated check that shows a control at work, or says that there is none. Results are in [Test results](security-test-results.md).

## 1. What we protect

| Asset | Why it matters |
|---|---|
| Approval records and artifact hashes | Forging one makes an unsafe policy look approved |
| Live OPA policy | Controls every access decision |
| Bundle signing key and Keycloak admin access | Control over the enforcement layer |
| Submitted architectures | Describe an organisation's weaknesses |
| Audit trail | The only evidence after an incident |
| LLM credential and budget | Direct financial loss |

## 2. Who might attack

- An outsider with no account.
- An authenticated user trying to exceed their role or tenant.
- An insider who wants their own change approved.
- An author of a malicious document that a user uploads.
- A compromised dependency, container image or lab workload.
- The model itself, producing confident but wrong or manipulated output.

## 3. Threats

Impact and likelihood are rated before controls: H high, M medium, L low.

| ID | Threat | STRIDE | Boundary | I / L | Main controls | Proof |
|---|---|---|---|---|---|---|
| T01 | Stolen or forged token used on the API | Spoofing | B2 | H / M | Full token validation, short lifetime, tokens kept out of the browser | `test_identity.py` |
| T02 | Token issued for another service replayed here | Spoofing | B2 | H / M | Strict audience check | `test_identity.py` |
| T03 | User reads another tenant's designs | Information disclosure | B3, B8 | H / M | OPA plus row-level security | `test_isolation.py`; browser journey |
| T04 | Uploaded document contains instructions that redirect an agent | Tampering | B4 | H / H | Data marking, no dangerous tools, human approval | `test_instructions_inside_a_request_have_no_effect`; scripted model only |
| T05 | Agent calls a tool outside its role | Elevation | B5 | H / M | Gateway allowlist and OPA | Policy tests of the tool allowlist |
| T06 | Generated policy grants too much but looks correct | Elevation | B7 | H / H | Human-written invariants, sandbox tests, reviewer sees a diff | 25 invariants; `test_the_faulty_first_policy_was_caught_and_corrected` |
| T07 | Generated policy and tests share one mistake | Elevation | B7 | H / M | Invariants that agents cannot edit | Invariants are files that no agent can write |
| T08 | Requester approves their own change | Elevation | B7 | H / M | SoD rule in OPA per artifact version | `test_who_may_not_approve`; browser journey |
| T09 | Artifact changed after approval | Tampering | B7 | H / M | Immutable versions, hash rechecked at promotion | Drill "tamper"; `test_wrong_hash_is_refused` |
| T10 | Forged message resumes a paused workflow | Spoofing | B3 | H / L | Resume carries only an id; database is the authority | `test_forged_messages_to_internal_services_are_refused` |
| T11 | Generated code escapes the sandbox | Elevation | B6 | H / L | Hardened container, isolated runner | Container options in `sandbox/runner.py`; no escape was attempted |
| T12 | Generated code sends data out | Information disclosure | B6 | H / M | No network, no secrets, size-limited output | Network is `none` in `sandbox/runner.py` |
| T13 | OPA stopped so that access opens up | Denial of service | B2 | H / L | Fail closed, alert | Drill "opa"; `test_unreachable_opa_is_a_denial` |
| T14 | Secrets or personal data sent to the LLM provider | Information disclosure | B4 | H / M | Scanning and redaction, reference-only state, warning at input | `test_secrets_are_removed`; known patterns only |
| T15 | Retrieval returns a document the user may not read | Information disclosure | B3 | H / M | Permission filter inside the query | `test_search_never_returns_another_organisations_document` |
| T16 | Poisoned knowledge document affects many designs | Tampering | B3 | H / L | Reviewed, versioned sources; citations traceable to a version | Not tested; sources are files in Git |
| T17 | Endless loops or oversized requests run up cost | Denial of service | B4 | M / H | Retry limits, budgets, cancel, rate limits | Limits in code; not tested to exhaustion |
| T18 | Reviewer approves without reading | Repudiation | B7 | H / H | Diff view, failed checks shown first, separate decisions for design and release | Failed checks come first on the page; people were not studied |
| T19 | Audit record altered or removed | Repudiation | B3 | H / L | Insert-only role, hash chain, external copy in production | `test_even_the_owner_cannot_change_evidence`; drill "audit" |
| T20 | Malicious script in generated Markdown or a diagram | Tampering | B1 | H / M | Sanitizing, Mermaid strict mode, content security policy | `test_unsafe_diagrams_are_refused` |
| T21 | Lab agent impersonates another workload | Spoofing | Lab | H / M | Container attestation with specific selectors | Demo C: unregistered container is refused |
| T22 | Revoked agent keeps working until its token expires | Elevation | Lab | H / M | Registry status checked on every decision | Demo C: suspended agent is refused with a valid token |
| T23 | Compromised package or image | Tampering | Build | H / M | Pinned digests, lock files, scanning, minimal images | Pinned versions, pip-audit, npm audit |
| T24 | Refused or failed security review shown as clean | Repudiation | B4 | H / M | Explicit "not completed" status that blocks approval | `test_requirement_without_an_answer_is_reported`; status "not completed" |
| T25 | Checkpoints expose request content | Information disclosure | B3 | M / M | Separate schema and role, references instead of content, retention limit | Database permissions in `test_isolation.py` |

## 4. OWASP coverage

**LLM Applications 2026**

| Risk | Threats |
|---|---|
| LLM01 Prompt Injection | T04 |
| LLM02 Sensitive Information Disclosure | T12, T14, T25 |
| LLM03 Excessive Agency | T05, T08 |
| LLM04 Supply Chain | T23 |
| LLM05 Data and Model Poisoning | T16 |
| LLM06 Unbounded Consumption | T17 |
| LLM07 Misinformation | T06, T07, T18, T24 |
| LLM08 Hidden Context Exposure | T14; prompts contain no secrets, so exposing one is low impact |
| LLM09 Vector and Embedding Weaknesses | T15, T16 |
| LLM10 Improper Output Handling | T06, T11, T20 |

**Agentic Applications 2026**

| Risk | Threats |
|---|---|
| ASI01 Agent Goal Hijack | T04 |
| ASI02 Tool Misuse and Exploitation | T05 |
| ASI03 Identity and Privilege Abuse | T08, T21, T22 |
| ASI04 Agentic Supply Chain Vulnerabilities | T23 |
| ASI05 Unexpected Code Execution | T11, T12 |
| ASI06 Memory and Context Poisoning | T16, T25 |
| ASI07 Insecure Inter-Agent Communication | T10; agents exchange validated typed state in one process |
| ASI08 Cascading Failures | T17, T24 |
| ASI09 Human-Agent Trust Exploitation | T18 |
| ASI10 Rogue Agents | T05, T22 |

## 5. Risks that remain

| Risk | Why it remains | Who must address it |
|---|---|---|
| A design is plausible but wrong for the organisation | Tools check rules, not business context | The approving architect |
| Prompt injection lowers the quality of advice without triggering a check | No complete technical defence exists | Reviewer; not measured, because no live model was used |
| Container escape through a kernel flaw | On a developer machine, containers share the host kernel. The chart uses gVisor, which can have flaws too. | Platform operations: keep gVisor current, use separate nodes |
| A database administrator rewrites history | Signed anchors reveal it, but only for records older than an hour and only if the anchors are out of reach of that person | Send the logs to write-once storage |
| The LLM provider keeps submitted text | Provider retention terms | Organisation's privacy review |
| Approval fatigue | Human behaviour | Process design, sampling by a second reviewer |

Review this document at the end of every phase and whenever a new tool, integration or role is added.
