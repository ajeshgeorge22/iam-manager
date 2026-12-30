# Demo script

About 12 minutes, on the running application. A recording without presenter is in [walkthrough.mp4](assets/demo/walkthrough.mp4).

## Prepare

1. `python scripts/dev.py up --lab --observe`, then `python scripts/dev.py demo` on an empty platform.
2. `python scripts/dev.py users` prints the password for all sample people.
3. Open three browser profiles, signed in as maya, daniel and rosa.

Say this first: **the company and all data are invented, and the agents' text is prepared, because no language model is connected. Sign-in, policy engine, sandbox, workload identity, approvals and audit are real.**

## 1. The problem and the dashboard (1 minute, daniel)

Agents on the left can reach tools on the right only through the gateway, and OPA decides each call. "Needs attention" lists what waits for a person.

## 2. From requirement to policy (5 minutes)

| Who | Do | Point out |
|---|---|---|
| maya | Workbench: enter "Design an authorization framework for returns APIs using RBAC, ABAC, least privilege and separation of duties." Start. | Specialists are chosen with a reason and work in parallel |
| maya | Watch the run | The first policy lets managers cross regions. A human-written test on OPA fails, and the agent corrects it. |
| maya | Open Approvals | Maya gets no Approve button, and the server would refuse as well |
| daniel | Open the review, approve | Checks first, exact version and hash |
| maya | Implementation | Code was written only after approval, and tested without network |
| rosa | Approvals, promote | A second person. The promotion service checks everything again and signs. |
| daniel | Policies, "Associate reads another store", Ask | The live policy refuses, with a reason |

## 3. Identity lab (4 minutes, daniel)

- **A. Passwordless.** Show the recorded results, or run `npm run passkey` in `e2e`. A password opens nothing. A look-alike address cannot use the passkey.
- **B. Authorization.** Press "Run now". Real calls to the inventory service: own store, another region, own order, another company.
- **C. Autonomous agent.** Press "Run now". The container is attested, gets short-lived credentials and is refused outside its scope. After suspension the same valid token is refused at once.

## 4. The large design (1 minute)

Open "Target-state IAM architecture for Northstar Retail Group" in the design studio and the roadmap. All seven design specialists took part. Download the package.

## 5. Evidence (1 minute, ines)

Audit trail, "Verify the chain". To show detection of a change, run `python scripts/drills.py audit` on a local installation.

## Questions to expect

| Question | Answer |
|---|---|
| Is this a live AI? | Not in this setup. The adapter exists and is untested against the live service. |
| What if the agent is manipulated? | It can write a bad draft. It has no tool to approve or publish. |
| Is it ready for production? | No. See [Limitations](limitations.md). |
| What happens when OPA is down? | Everything is refused. `python scripts/drills.py opa` shows it. |
