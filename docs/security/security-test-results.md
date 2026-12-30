# Test results

Measured on 30 December 2026 on one laptop (8 logical processors, 15.7 GB memory, Docker Desktop on Windows 11), against the running stack started from an empty state. Security and quality tests are listed together, because most of them check a control.

The agents ran with the scripted model. **These results show how the workflow, controls and integrations behave. They do not measure the advice of a language model.**

## Summary

| Check | Result | Run it yourself |
|---|---|---|
| Backend, identity, isolation, workflow and lab tests | 76 of 76 passed | `python scripts/dev.py test` |
| OPA policy tests: application, design rules, human-written invariants | 53 of 53 passed (18, 10, 25) | `opa test`, see the CI workflow |
| Failure drills | 7 of 7 passed | `python scripts/drills.py` |
| Lab demonstrations B, C and lifecycle | 34 of 34 steps as expected | "Run now" on the Identity lab page |
| Demo A, passkeys in Chrome | 8 of 8 passed | `npm run passkey` in `e2e` |
| Complete journey in Chrome | 11 of 11 passed | `node platform.mjs` in `e2e` |
| Twelve pages, dark, light and phone: WCAG rules, overflow, script errors | 37 of 37 passed | `node pages.mjs` in `e2e` |
| Workflow evaluation | 8 of 8 passed | `python scripts/dev.py evals` |
| Frontend unit tests | 12 of 12 passed | `npx vitest run` in `frontend` |

The evaluation is not independent evidence: the scripted model's keyword rules were adjusted while the same eight cases were in use.

## Attacks that were refused

| Attempt | Result |
|---|---|
| Changed, unsigned or foreign token | 401 |
| ID token or lab token used at the API | 401 |
| Sign-in with password grant | Disabled |
| Reading another organisation's request, by API and in the database | 404, no rows |
| Requester, release manager, administrator or auditor approves | 403 |
| Approval with a different hash | 409 |
| Policy changed in the database after approval, then promoted | 409, live policy unchanged |
| Promotion with an expired approval | 409 |
| Forged message to sandbox or promotion service | 403 |
| Form on another website acts for a signed-in person | 403 |
| Instructions hidden in a request | No effect (scripted model only) |
| Changed or removed audit record | Found, with its number |
| Replayed, changed, unsigned or unrequested SAML response | Refused |
| Passkey used from a look-alike address, or without its owner | Refused by the browser |
| Same image in an unregistered container asks for an identity | Refused by SPIRE |
| Suspended agent with a valid token | 403 on the next call |
| OPA switched off | Platform 403, inventory service 503 |

## Response times

Eight callers at once, 224 calls for each address. The limit is 300 ms for 95 of 100 calls.

| Read | Median | 95th percentile |
|---|---|---|
| Dashboard | 121 ms | 165 ms |
| Requests | 85 ms | 122 ms |
| Approvals | 105 ms | 181 ms |
| Policies | 95 ms | 170 ms |
| Agent registry | 66 ms | 93 ms |

An earlier run, with other checks running on the same laptop, measured 334 ms for the dashboard, which is above the limit.

**Authorization decisions meet the 20 ms target only under moderate load.**

| Situation | 95th percentile |
|---|---|
| 4 callers, 1,200 calls | 12.9 ms |
| 10 callers | 16.2 and 20.2 ms in two runs. The test was then changed to 4 callers. |
| As seen by the services while several workflows run | About 50 ms (Grafana) |
| OPA's own work, without waiting and network | 0.2 ms |

The time is lost in waiting on a busy laptop, not in the policy engine.

## Scans

| Scan | Result |
|---|---|
| Bandit | No high finding. One medium finding accepted: a status file in `/tmp` of a lab container. |
| pip-audit | No known vulnerability in the application's packages. `pip` itself is affected. It was removed from the service images and remains in the test image and in the sandbox job image, which has no network. |
| npm audit | None in the frontend's production packages or the browser tests |
| Gitleaks | No secret in committed files. One deliberate fake key in a test is allowed. |
| Helm chart | 19 of 19 resources valid (kubeconform) |
| Terraform | Format and validation passed |
| CI workflow | actionlint passed; it has never run on GitHub |

Container base images were not scanned.

## Resources

Core platform, lab and observability together use about 3.2 GB of memory after start.

## Not tested

A live language model, an expired access token, attempts to escape the sandbox, a real security key, a screen reader, failure of a machine, restore from backup, installation on Kubernetes, and an independent penetration test.
