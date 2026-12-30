# Approval workflow

For approvers, release managers and auditors. It explains who decides what, and which evidence remains.

## Who does what

| Person | Sample | Can | Cannot |
|---|---|---|---|
| Architect | maya | Submit, answer questions, revise own requests, propose agents | Approve anything |
| Security reviewer | daniel | Approve or reject designs and agents | Decide on own requests, promote what they approved |
| Release manager | rosa | Promote an approved policy, return to the baseline | Approve |
| Platform administrator | omar | Revoke agents | Read designs, approve |
| Auditor | ines | Read everything in the organisation | Change anything |

OPA decides this for every call, using [authz.rego](../../policies/platform/authz.rego). Hiding a button in the browser is only a convenience.

## From request to live policy

1. An architect submits a requirement. Agents draft the design. Checks run without a language model.
2. The run stops. The approval page shows failed checks and warnings first, then the content and its hash.
3. **First decision:** a security reviewer approves the design. Only then is code generated and tested.
4. **Second decision:** a release manager, who must be a different person, promotes the exact policy that was tested.
5. The promotion service reads both approvals again, compares the hashes, checks the expiry, runs the human-written tests again, signs the bundle and asks OPA which release it now runs.

Agents have no tool to approve or promote. An approval waits 7 days and can be used for 72 hours.

## How the integrity is protected

<!-- diagram: 10-human-approval-sequence -->
```mermaid
sequenceDiagram
  autonumber
  participant G as LangGraph worker
  participant DB as PostgreSQL
  participant API as API service
  participant O as OPA
  actor R as Reviewer
  participant P as Promotion service
  G->>DB: Store immutable artifact version and SHA-256
  G->>DB: Create approval request with expiry
  G->>G: interrupt, checkpoint saved, worker released
  R->>API: Open review, see content and hash
  R->>API: Approve, sending the hash that was reviewed
  API->>O: May this person approve this artifact?
  alt Requester or author, wrong role, wrong tenant, or OPA down
    O-->>API: Deny
    API-->>R: 403, attempt audited
  else Allowed
    API->>DB: Lock request, compare hash and expiry
    alt Hash changed or request expired
      API-->>R: 409, review the current version
    else Match
      API->>DB: Insert approval record and audit event together
      API->>G: Resume with approval id only
      G->>DB: Re-read approval, compare hash again
      G->>G: Continue to implementation
    end
  end
  Note over R,P: Promotion to a live system is a second, separate approval
  R->>P: Promote approved version
  P->>DB: Recompute hash, check approval still valid
  P->>O: Publish signed policy bundle
```
<!-- /diagram -->

- **Hash.** SHA-256 over canonical JSON (RFC 8785) for structured artifacts, and over a sorted manifest of file hashes for packages.
- **Versions are immutable.** An edit creates a new version with no approval.
- **Expiry.** An unanswered request expires after 7 days. An approval must be used within 72 hours. Both are configurable.
- **Two decisions.** Approving a design allows code generation. Making anything live needs a second approval for the exact tested artifact.
- **Nothing is deployed automatically.** In this project, promotion affects only the local lab.

Actions needing approval: architecture baselines, security standards, policy promotion, IAM configuration, Terraform, privileged-access exceptions, wider agent permissions, and credential lifecycle changes.

## Evidence

| Question | Where |
|---|---|
| Who approved this exact version? | Approval record: person, time, comment, SHA-256 |
| Why was this recommended? | Recommendation, its requirement and its cited source |
| Which tests ran on it? | Test runs, linked to the hash |
| Who tried something forbidden? | Audit events with the decision `denied` |
| Was the trail changed? | Audit page, "Verify the chain" |
| What do I give an external auditor? | "Export package" on the request: Markdown, files and a manifest of hashes |

The chain shows changes to stored records. It cannot show that the newest records were cut off at the end, or that a database administrator rebuilt it completely. Copy the latest hash regularly to storage that the same administrator cannot write.

## Exceptions

There is no way to skip an approval, also not for administrators. In an emergency, return to the baseline policy, which a release manager may do alone, or revoke the agent.
