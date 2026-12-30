# Architecture review process

## Before you approve

- Read failed checks and warnings first. A check that did not run says **not completed**. Do not treat it as passed.
- With the default setting, the content is prepared text and the page says so. Checks prove rules, not business fit.
- Compare the assumptions with what you know about the organisation.
- For a policy, try your own cases in the simulator against the candidate.
- Write down why. The comment becomes part of the evidence.

Reject when the design solves the wrong problem. Ask for a revision when it solves the right problem badly.

## Review checklist

| Area | Questions |
|---|---|
| Fit | Does the design answer every requirement? Which assumptions would change it? |
| People | Is there a sign-in, recovery and leaver path for each population? |
| Access | Default deny? Separation of duties? Who maintains the attributes? |
| Machines and agents | Own identity, owner, end date, way to stop it? |
| Privileged access | No standing access, alert on break-glass, review afterwards? |
| Migration | Does every wave have a rollback and an exit criterion? |
| Risks | Does every high finding have an owner and a date? |
| Evidence | Do the cited sources really support the recommendation? |

## Outcomes

| Decision | Use it when |
|---|---|
| Approve | The design is right and remaining risks are accepted by name |
| Revise | It solves the right problem badly. Your comments go back to the agents. |
| Reject | It solves the wrong problem. The request is closed. |

A complete example is in [Sample review report](sample-review-report.md).

## AI agents

An architect proposes an agent with owner, purpose, scope and end date. A different person approves it. Revoking works on the next call, because the registry is read for every decision. When an owner leaves, someone must reassign or revoke the agent: this is not automatic.

Review the registry at least every quarter: does each agent still have an owner who works here, a purpose, and the smallest useful scope?
