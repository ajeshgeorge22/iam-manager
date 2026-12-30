# Agent orchestration

## 1. Supervisor and specialists

<!-- diagram: 03-supervisor-agents -->
```mermaid
flowchart TB
  req(["Requirement"]) --> sup["IAM Supervisor<br/>classify, decompose, route, gate"]
  subgraph design["Design specialists - run in parallel"]
    a1["1 Enterprise IAM architecture"]
    a2["2 Authentication and federation"]
    a3["3 Authorization and policy"]
    a4["4 Identity governance"]
    a5["5 Non-human and AI-agent identity"]
    a6["6 PAM, PKI and machine trust"]
    a7["7 Modernization and migration"]
  end
  sup --> a1 & a2 & a3 & a4 & a5 & a6 & a7
  a1 & a2 & a3 & a4 & a5 & a6 & a7 --> syn["Aggregate and synthesize"]
  syn --> a8["8 Security and governance review"]
  a8 --> val{{"Deterministic validators<br/>schema, design rules, opa test"}}
  val --> hum[/"Human approval"/]
  hum --> a9["9 Engineering and implementation"]
  a9 --> sbx{{"Sandbox tests"}}
  sbx --> a10["10 Advisory and standards<br/>ADRs, KPIs, roadmap"]
  a10 --> out(["Architecture package"])
```
<!-- /diagram -->

The ten specialists are roles, not ten processes. Each has its own prompt, output schema and tools. One LangGraph node runs whichever specialist is needed, several at a time, and all of them run in the agent worker.

**What this means for identity.** SPIRE attests processes and containers, so roles inside one worker cannot each hold a genuinely separate attested identity. The specialists therefore share the worker's workload identity, and the tool gateway limits each role to its own tools. The autonomous agents in the lab do run in separate containers, and each has its own SPIFFE ID. The documentation and dashboard keep the two cases apart.

## 2. Specialists

Every specialist also receives the read-only tools `knowledge.search` and `request.read`.

| # | Agent | Output schema | Extra tools | Runs |
|---|---|---|---|---|
| 1 | Enterprise IAM architecture | `IAMArchitectureDesign` | `diagram.validate` | Design, parallel |
| 2 | Authentication and federation | `AuthenticationArchitecture` | `design_rules.check` | Design, parallel |
| 3 | Authorization and policy | `AuthorizationArchitecture` | `policy.format`, `policy.test_candidate` | Design, parallel |
| 4 | Identity governance | `IdentityGovernanceDesign` | `design_rules.check` | Design, parallel |
| 5 | Non-human and AI-agent identity | `NonHumanIdentityDesign` | `design_rules.check` | Design, parallel |
| 6 | PAM, PKI and machine trust | `PrivilegedAccessAndPKIDesign` | `design_rules.check` | Design, parallel |
| 7 | Modernization and migration | `IAMModernizationPlan` | `dependency.order_waves` | Design, parallel |
| 8 | Security and governance review | `IAMSecurityAssessment` | `design_rules.check` | After synthesis |
| 9 | Engineering and implementation | `IAMImplementationPackage` | `sandbox.run_template` | After approval |
| 10 | Advisory and standards | `ArchitectureGovernancePackage` | `diagram.validate` | Packaging |

No agent has a tool to approve, promote, deploy, change permissions, read secrets, run a shell command or call an arbitrary URL. Those tools do not exist, so a prompt injection cannot reach them.

### What stays ordinary code

Wave ordering (a topological sort), hashing, diagram parsing, diffing, traceability checks, cost accounting, SoD detection and routing after a validator are all deterministic. The supervisor uses the LLM only to classify, decompose and reconcile.

### Shared output fields

Every output schema includes the following, so evidence can be checked by code:

- `recommendations[]`: id, statement, rationale, `requirement_ids[]`, `evidence[]`, confidence
- `evidence[]`: source id and section from the knowledge base, or `type: assumption`
- `open_questions[]` and `risks[]`

A validator rejects any citation whose source id was not actually returned to that agent. This catches invented references. It cannot prove that the source supports the claim. A person must judge that.

## 3. Workflow

<!-- diagram: 04-langgraph-workflow -->
```mermaid
flowchart TB
  S([START]) --> classify
  classify -->|essential input missing| wait[/"await_answers - interrupt"/]
  wait --> clarify --> classify
  classify -->|complete| plan["supervisor_plan"]
  plan -->|"Send, one per selected agent"| spec["specialist<br/>in parallel"]
  spec --> agg["aggregate"]
  agg -->|a proposal has no source| research["research"] --> spec
  agg -->|proposals differ| rec["reconcile"] --> agg
  agg -->|consistent| synth["synthesize"]
  synth --> review["security_review"]
  review -->|blocking finding| plan
  review -->|pass| polval{{"validate_policy<br/>deterministic"}}
  polval -->|fail| polfix["correct_policy"]
  polfix -->|corrected policy is reviewed again| spec
  polval -->|pass| prep["prepare_approval"] --> gate[/"approval_gate - interrupt"/]
  gate --> verify{{"verify_approval<br/>re-read record, compare hash"}}
  verify -->|revise| plan
  verify -->|stale or mismatch| prep
  verify -->|rejected| closed["close_rejected"] --> X2([END])
  verify -->|approved| impl["generate_implementation"]
  impl --> sbx{{"sandbox_test"}}
  sbx -->|fail| impl
  sbx -->|pass| pack["package"] --> E([END])
  classify & plan & agg & review & polval & sbx -.->|limit reached| esc["escalate<br/>stop and record"]
  esc --> X([END - needs a person])
```
<!-- /diagram -->

### Routing and limits

| Condition | Goes to | Limit |
|---|---|---|
| Essential requirement missing | `clarify` | 3 rounds |
| A proposal has no source | `research`, then the same agents again | 2 |
| Recommendations conflict | `reconcile` | 2 |
| Blocking security finding | `supervisor_plan`, affected agents only | 2 |
| Policy test fails | `correct_policy`, the authorization agent, then security review again | 3 |
| Sandbox test fails | `generate_implementation` with the test output | 3 |
| Invalid agent output | Same agent, with the validation error | 2 |
| Rejected by a reviewer | `supervisor_plan`, with the comments | Decided by people |

Reaching any limit goes to `escalate`: the run stops, keeps its partial results, and is marked as needing a person. It never continues with a failed check. Each run also has limits on tokens, cost and elapsed time, checked before every LLM call.

A corrected policy goes back through security review. Otherwise a policy could reach the approver in a form no reviewer had assessed.

### Shared state

State is a typed model. Large documents live in the artifact store, and state holds references (`artifact_id`, `version`, `sha256`). This keeps checkpoints small and stops sensitive text from being copied between agents.

| Group | Fields | Merge rule |
|---|---|---|
| Identity | `request_id`, `user_id`, `organization_id`, `user_roles`, `graph_version` | Set once |
| Requirements | `business_requirements`, `technical_requirements`, `iam_domains`, `architecture_constraints` | Replace, supervisor only |
| Routing | `selected_agents`, `workflow_status` | Replace |
| Findings | `agent_findings` | Merge by agent and revision |
| Designs | `architecture_design`, `authentication_design`, `authorization_design`, `governance_design`, `nonhuman_identity_design`, `pam_pki_design`, `modernization_plan` | Replace; one writer per field |
| Assurance | `security_assessment`, `policy_validation_results`, `security_test_results` | Replace, keyed by artifact hash |
| Registers | `risk_register`, `architecture_decisions`, `implementation_artifacts` | Merge by id |
| Approval | `approval_status`, `approval_metadata` | Replace, `verify_approval` only |
| Control | `retry_count`, `budget` | Add per loop |
| Record | `error_events`, `audit_events` | Append, unique id |
| Output | `final_deliverables` | Replace |

`pam_pki_design`, `graph_version` and `budget` are additions to the specified list. Agent 6 had no field for its output, and the other two support safe resume and spending limits.

`user_roles` is for display and routing. Authorization always re-reads the current roles, because a run can pause for days while someone's access changes.

### Pausing and resuming

LangGraph restarts a node from its beginning when it resumes, which leads to these rules:

1. `await_answers` and `approval_gate` contain only the interrupt. Database writes happen in separate nodes and are safe to repeat.
2. The resume value carries only an approval id. `verify_approval` reads the record from the database and compares hashes, so a forged resume message achieves nothing.
3. Each run records its `graph_version`. A public report describes approvals being silently lost after a node was renamed, so nodes with paused runs keep their names. No automated test covers this.

## 4. LLM integration

LangGraph handles orchestration. Model calls go through a small `LLMClient` interface built on the provider's official SDK, rather than LangChain model wrappers.

```python
class LLMClient(Protocol):
    async def complete(
        self, *, role: AgentRole, system: str, messages: list[Message],
        output: type[T], effort: Effort, budget: RunBudget,
    ) -> LLMResult[T]: ...
```

| Setting | Decision |
|---|---|
| Default model | `claude-opus-5-6` for every role, configurable by role |
| Effort | Set explicitly: `low` to classify, `medium` for specialists, `high` for security review and Rego. Not tuned yet, because that needs a live model. |
| Structured output | JSON-schema output, then Pydantic validation, then domain validators |
| Streaming | On for all specialist calls, with a progress indicator in the interface |
| Default without a credential | A scripted client that returns prepared text, chosen by keywords. The interface shows a banner while it is active. |
| Status of the Claude adapter | Written, never run against the live service |

**Response handling.** The adapter checks the stop reason before reading any content:

| Stop reason | Action |
|---|---|
| `end_turn` | Parse, then validate |
| `schema_enforcement_failed` | Discard and retry within the limit |
| `max_tokens` | Discard; retry once with a higher limit |
| `refusal` | Record the category, use the provider's fallback, then escalate |

Refusals need planning here. Threat modeling and attack descriptions are legitimate, but a provider's cyber-safety classifier may decline some of them. A refused review is reported as **not completed**, never as "no findings".

Schemas avoid free-form dictionary fields, which can come back empty without an error under JSON-schema output. Lists of typed items are used instead.

`claude-opus-5-6` requires 30-day data retention by the provider. That is acceptable for synthetic data, and an organisation would need to review it before entering anything real.

**Cost.** A full ten-agent run is estimated at 2 to 4.50 US dollars, assuming 12 to 20 calls averaging 15,000 input and 5,000 to 8,000 output tokens at 4 and 20 dollars per million. This is a planning estimate. It was never measured, because no live model was used. The default hard limit is 5 dollars per run.

## 5. Knowledge and retrieval

- Content: summaries written for this project with links to the original standards, and synthetic reference designs. Copyrighted standards such as ISO 27001 are referenced, not copied.
- Search combines PostgreSQL full-text search with pgvector. Embeddings come from a small local model, so documents are not sent to another provider.
- Permission filters are part of the database query, not applied to results afterwards.
- Retrieved text enters the prompt inside marked data blocks with a source id, and never in the system prompt.

## 6. Evaluation

`evals/cases.json` has one case for each of the eight use cases. Code checks routing, schema validity, required elements, policy tests and whether cited sources exist. With the scripted model this shows that the workflow and its controls work, not that advice is good.

Before a live model is trusted, this needs many more cases for each agent, labels written by people, and a judge for clarity and relevance that is calibrated against those labels.
