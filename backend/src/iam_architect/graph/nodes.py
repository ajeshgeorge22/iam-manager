"""Workflow nodes. Routing after a check is ordinary code; only drafting and judgement use the model."""

import uuid
from datetime import timedelta
from typing import Any

from langgraph.types import Send, interrupt
from sqlalchemy import delete, select, update

from iam_architect.agents.registry import SPECIALISTS
from iam_architect.core import events
from iam_architect.core.config import settings
from iam_architect.core.hashing import sha256_of
from iam_architect.core.telemetry import FINDINGS, POLICY_TESTS, WORKFLOWS
from iam_architect.db import models as m
from iam_architect.db.session import tenant_session
from iam_architect.governance import audit
from iam_architect.graph import store
from iam_architect.graph.llm_step import Execution, now
from iam_architect.graph.state import GraphState, SpecialistState
from iam_architect.llm.base import LLMClient, LLMError
from iam_architect.schemas import designs as d
from iam_architect.tools import gateway
from iam_architect.tools.sandbox import JobResult
from iam_architect.validators.checks import find_conflicts, output_problems, uncovered_requirements

LIMITS = {"clarify": 3, "research": 2, "reconcile": 2, "redesign": 2, "policy": 3, "implementation": 3, "invalid": 2}
STAGES = 8


def ids(state: Any) -> tuple[uuid.UUID, uuid.UUID]:
    return uuid.UUID(state["organization_id"]), uuid.UUID(state["request_id"])


def requirements(state: Any) -> list[dict[str, str]]:
    return [*state.get("business_requirements", []), *state.get("technical_requirements", [])]


def used(state: GraphState, loop: str) -> int:
    return state.get("retry_count", {}).get(loop, 0)


class Nodes:
    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    # --- Intake -----------------------------------------------------------------

    async def classify(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        await store.set_stage(org, request_id, 1, "Understanding the request", status="running")
        async with tenant_session(org) as session:
            request = await session.get_one(m.ArchitectureRequest, request_id)
        async with Execution(self.llm, org, request_id, "supervisor", "Classify the request and split it into requirements.") as run:
            result = await run.ask(d.Classification, {"request": request.text, "clarifications": request.clarifications}, effort="low")
            run.summary = f"{len(result.domains)} domains, {len(result.missing)} questions"
        async with tenant_session(org) as session:
            for table, items in ((m.BusinessRequirement, result.business_requirements), (m.TechnicalRequirement, result.technical_requirements)):
                await session.execute(delete(table).where(table.request_id == request_id))
                session.add_all(table(organization_id=org, request_id=request_id, key=i.key, text=i.text) for i in items)
            row = await session.get_one(m.ArchitectureRequest, request_id)
            row.title, row.constraints = result.title, result.constraints
            row.domains = [i.model_dump() for i in result.domains]
            answered = {c["question"] for c in row.clarifications}
            missing = [q for q in result.missing if q not in answered]
            row.questions = missing
        return {
            "business_requirements": [i.model_dump() for i in result.business_requirements],
            "technical_requirements": [i.model_dump() for i in result.technical_requirements],
            "iam_domains": [i.model_dump() for i in result.domains],
            "architecture_constraints": result.constraints,
            "missing": missing,
            "selected_agents": [],
        }

    def after_classify(self, state: GraphState) -> str:
        if not state["missing"]:
            return "supervisor_plan"
        return "await_answers" if used(state, "clarify") < LIMITS["clarify"] else "escalate"

    async def await_answers(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        await store.set_stage(org, request_id, 1, "Waiting for your answers", status="needs_input")
        return {"retry_count": {"clarify": 1}}

    async def clarify(self, state: GraphState) -> dict[str, Any]:
        interrupt({"kind": "clarification", "questions": state["missing"]})
        return {"missing": []}

    async def supervisor_plan(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        pending = state.get("selected_agents") or []
        feedback = {a["agent"]: a["feedback"] for a in pending if a.get("feedback")}
        await store.set_stage(org, request_id, 2, "Choosing specialists", status="running")
        async with Execution(self.llm, org, request_id, "supervisor", "Choose the specialists this request needs.") as run:
            context = {"request": "", "requirements": requirements(state), "domains": state["iam_domains"], "affected_agents": sorted(feedback)}
            result = await run.ask(d.SupervisorPlan, context, effort="low", feedback=[f for fs in feedback.values() for f in fs])
            chosen = [a.model_dump() | {"feedback": feedback.get(a.agent, [])} for a in result.agents if SPECIALISTS[a.agent].designs]
            run.summary = "Selected " + ", ".join(SPECIALISTS[a["agent"]].title for a in chosen)
        if not chosen:
            return {"selected_agents": [], "stop_reason": "no specialist fits this request"}
        return {"selected_agents": chosen}

    def dispatch(self, state: GraphState) -> list[Send] | str:
        if state.get("stop_reason") or not state["selected_agents"]:
            return "escalate"
        return [
            Send("specialist", {
                "request_id": state["request_id"], "organization_id": state["organization_id"],
                "agent": a["agent"], "task": a["task"], "reason": a["reason"], "feedback": a.get("feedback", []),
                "extra_query": a.get("extra_query", ""),
                "context": {"requirements": requirements(state), "constraints": state["architecture_constraints"],
                            "resolved_decisions": state.get("resolved_decisions", [])},
            })
            for a in state["selected_agents"]
        ]

    # --- Specialist: one role, from sources to a checked and stored design ----------

    async def specialist(self, state: SpecialistState) -> dict[str, Any]:
        org, request_id = ids(state)
        role = SPECIALISTS[state["agent"]]
        await store.set_stage(org, request_id, 3, "Specialists at work")
        try:
            output, ref = await self.run_agent(org, request_id, role.name, state["task"], state["context"],
                                               reason=state["reason"], feedback=state["feedback"], query=state.get("extra_query", ""))
        except (gateway.ToolFailed, gateway.ToolDenied, LLMError, ValueError) as exc:
            return {"error_events": [{"agent": role.name, "error": str(exc)}]}
        return {
            role.design_field: ref,
            "agent_findings": {role.name: {"ref": ref, "sourced": any(e["kind"] == "source" for r in output["recommendations"] for e in r["evidence"])}},
            "decisions": {role.name: {x["key"]: {"value": x["value"], "reason": x["reason"]} for x in output["decisions"]}},
        }

    async def run_agent(self, org: uuid.UUID, request_id: uuid.UUID, agent: str, task: str, context: dict[str, Any], *,
                        reason: str = "", feedback: list[str] | None = None, query: str = "") -> tuple[dict[str, Any], store.Ref]:
        role = SPECIALISTS[agent]
        feedback = list(feedback or [])
        async with Execution(self.llm, org, request_id, agent, task, reason, attempt=2 if feedback else 1) as run:
            caller = gateway.Caller(org, request_id, agent, run.id)
            request = await gateway.call(caller, "request.read")
            sources = await gateway.call(caller, "knowledge.search", query=f"{role.search} {query}".strip()[:2000], limit=8)
            full = {"request": request["text"], "clarifications": request["clarifications"], "sources": sources, **context}
            known = {s["source_id"] for s in sources}
            keys = {r["key"] for r in context.get("requirements", [])}
            for attempt in range(LIMITS["invalid"] + 1):
                output = await run.ask(d.OUTPUTS[agent], full, effort=role.effort, feedback=feedback)
                problems = output_problems(output, known, keys)
                if not problems:
                    break
                if attempt == LIMITS["invalid"]:
                    raise ValueError(f"{agent} output is invalid: {problems[0]}")
                feedback = [*feedback, *problems]
            if agent == "modernization":
                await gateway.call(caller, "dependency.order_waves", applications=[a.model_dump() for a in output.applications])  # type: ignore[attr-defined]
            if output.diagrams and agent in ("architecture", "advisory"):
                await gateway.call(caller, "diagram.validate", diagrams=[{"name": g.name, "mermaid": g.mermaid} for g in output.diagrams])
            content = output.model_dump()
            ref = await store.save_output(org, request_id, run.id, agent, role.title, content)
            run.summary = output.summary
        return content, ref

    # --- Bringing the designs together ----------------------------------------------

    async def aggregate(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        await store.set_stage(org, request_id, 4, "Combining the designs")
        return {"selected_agents": []}

    def after_aggregate(self, state: GraphState) -> str:
        if state.get("error_events"):
            return "escalate"
        if any(not f["sourced"] for f in state["agent_findings"].values()) and used(state, "research") < LIMITS["research"]:
            return "research"
        if find_conflicts(state.get("decisions", {}), state.get("resolved_decisions", [])):
            return "reconcile" if used(state, "reconcile") < LIMITS["reconcile"] else "escalate"
        return "synthesize"

    async def research(self, state: GraphState) -> dict[str, Any]:
        """Send agents that cited nothing back with a wider search built from the requirements."""
        wider = " ".join(r["text"] for r in requirements(state))[:1500]
        return {
            "selected_agents": [
                {"agent": a, "task": "Support your recommendations with sources.", "reason": "No source was cited.",
                 "feedback": ["Cite the supplied sources where they support a recommendation."], "extra_query": wider}
                for a, f in sorted(state["agent_findings"].items()) if not f["sourced"]
            ],
            "retry_count": {"research": 1},
        }

    async def reconcile(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        conflicts = find_conflicts(state["decisions"], state.get("resolved_decisions", []))
        async with Execution(self.llm, org, request_id, "supervisor", "Resolve settings on which specialists disagree.") as run:
            result = await run.ask(d.Reconciliation, {"request": "", "conflicts": conflicts}, effort="low")
            offered = {c["key"]: {o["value"] for o in c["options"]} for c in conflicts}
            resolved = [r.model_dump() for r in result.resolved if r.value in offered.get(r.key, set())]
            run.summary = "Settled different proposals: " + ", ".join(f"{r['key'].replace('_', ' ')} is {r['value']}" for r in resolved) if resolved else "No differences to settle"
        return {"resolved_decisions": [*state.get("resolved_decisions", []), *resolved], "retry_count": {"reconcile": 1}}

    async def synthesize(self, state: GraphState) -> dict[str, Any]:
        """Assemble the package people approve. It contains the full designs, so its hash covers all of them."""
        org, request_id = ids(state)
        async with tenant_session(org) as session:
            request = await session.get_one(m.ArchitectureRequest, request_id)
            designs = {a: await store.load(session, f["ref"]) for a, f in sorted(state["agent_findings"].items())}
            content = {
                "title": request.title, "request": request.text, "clarifications": request.clarifications,
                "requirements": requirements(state), "constraints": state["architecture_constraints"],
                "designs": designs, "resolved_decisions": state.get("resolved_decisions", []),
                "produced_by": {"mode": self.llm.mode, "model": self.llm.model},
            }
            ref = await store.save_version(session, org, request_id, "design_package", "Design package", content, "supervisor", "system")
        return {"package": ref}

    async def _package(self, state: GraphState) -> dict[str, Any]:
        org, _ = ids(state)
        async with tenant_session(org) as session:
            return await store.load(session, state["package"])

    # --- Assurance ------------------------------------------------------------------

    async def security_review(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        await store.set_stage(org, request_id, 5, "Security review")
        package = await self._package(state)
        caller = gateway.Caller(org, request_id, "security")
        rule_findings = await gateway.call(caller, "design_rules.check", design=package["designs"])
        context = {"requirements": requirements(state), "design": package["designs"], "rule_findings": rule_findings}
        output, ref = await self.run_agent(org, request_id, "security", "Review the combined design with STRIDE.", context)
        # The reviewer may add findings but can never lose one that a rule produced.
        reported = {f["source"] for f in output["findings"] if f["blocking"]}
        blocking_rules = [f for f in rule_findings if f["severity"] == "blocking"]
        dropped = [f for f in blocking_rules if f["rule"] not in reported]
        await store.save_security(org, request_id, output, ref)
        for finding in output["findings"]:
            FINDINGS.labels(finding["severity"]).inc()
        affected: dict[str, list[str]] = {}
        for f in output["findings"]:
            if f["blocking"]:
                affected.setdefault(f["affected_agent"], []).append(f"{f['source']}: {f['title']}")
        for f in dropped:
            affected.setdefault(f["agent"], []).append(f"{f['rule']}: {f['message']}")
        redo = [{"agent": a, "feedback": msgs} for a, msgs in sorted(affected.items()) if a in state["agent_findings"]]
        return {
            "security_assessment": ref, "security_passed": not affected,
            "selected_agents": redo, "retry_count": {"redesign": 1} if affected else {},
        }

    def after_security(self, state: GraphState) -> str:
        if state["security_passed"]:
            return "validate_policy"
        if not state["selected_agents"] or used(state, "redesign") > LIMITS["redesign"]:
            return "escalate"
        return "supervisor_plan"

    async def validate_policy(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        package = await self._package(state)
        design = package["designs"].get("authorization")
        if design is None:
            return {"policy_validation_results": {"status": "not applicable"}}
        await store.set_stage(org, request_id, 5, "Testing the policy on OPA")
        ref = state["authorization_design"]
        caller = gateway.Caller(org, request_id, "authorization")
        result: JobResult = await gateway.call(caller, "policy.test_candidate", rego=design["rego"])
        async with tenant_session(org) as session:
            session.add(
                m.PolicyTestResult(organization_id=org, request_id=request_id, artifact_version_id=uuid.UUID(ref["version_id"]),
                                   sha256=ref["sha256"], suite="human-written invariants", status=result.status,
                                   passed=result.passed, failed=result.failed, details=result.details)
            )
        POLICY_TESTS.labels("invariants", "passed").inc(result.passed)
        POLICY_TESTS.labels("invariants", "failed").inc(result.failed)
        return {
            "policy_validation_results": {"status": result.status, "passed": result.passed, "failed": result.failed,
                                          "failures": [x["name"] for x in result.details if not x["passed"]] or ([result.output[:400]] if result.status == "failed" else []),
                                          "note": result.output[:300]},
            "retry_count": {"policy": 1} if result.status == "failed" else {},
        }

    def after_policy(self, state: GraphState) -> str:
        status = state["policy_validation_results"]["status"]
        if status in ("passed", "not applicable"):
            return "prepare_approval"
        if status == "failed" and used(state, "policy") <= LIMITS["policy"]:
            return "correct_policy"
        return "escalate"

    async def correct_policy(self, state: GraphState) -> dict[str, Any]:
        """The corrected policy goes back through assembly and security review, like any other change."""
        failures = state["policy_validation_results"]["failures"]
        return {"selected_agents": [{"agent": "authorization", "task": "Correct the policy so that the failed tests pass.",
                                     "reason": f"{len(failures)} policy test{'s' if len(failures) != 1 else ''} failed.", "feedback": [f"Policy test failed: {f}" for f in failures]}]}

    # --- Approval -------------------------------------------------------------------

    async def prepare_approval(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        package = await self._package(state)
        uncovered = uncovered_requirements(package["requirements"], list(package["designs"].values()))
        policy = state["policy_validation_results"]
        async with tenant_session(org) as session:
            security = await store.load(session, state["security_assessment"])
            high = sum(f["severity"] in ("high", "critical") for f in security["findings"])
            checks = [
                {"name": "Every requirement is answered", "status": "passed" if not uncovered else "warning",
                 "detail": f"No recommendation links to {', '.join(uncovered)}" if uncovered else f"{len(package['requirements'])} requirements traced"},
                {"name": "Design rules", "status": "passed", "detail": "No blocking rule failed"},
                {"name": "Security review", "status": "warning" if high else "passed", "detail": f"{security['verdict']}, {high} high-risk finding{"s" if high != 1 else ""} open"},
                {"name": "Policy tests on OPA", "status": "passed" if policy["status"] == "passed" else "not applicable",
                 "detail": f"{policy.get('passed', 0)} human-written tests passed" if policy["status"] == "passed" else "This design contains no policy"},
                {"name": "Output format and citations", "status": "passed", "detail": "Every citation matches a retrieved source"},
            ]
            if self.llm.mode != "live":
                checks.append({"name": "Source of the content", "status": "warning", "detail": "Prepared text, not written by a language model"})
            await open_approval(session, org, request_id, state["package"], "design", checks)
            row = await session.get_one(m.ArchitectureRequest, request_id)
            row.status, row.stage, row.stage_label = "awaiting_approval", 6, "Waiting for approval"
            audit.record(session, org, actor_kind="system", actor="workflow", action="approval.requested", target_kind="artifact_version",
                         target_id=state["package"]["version_id"], sha256=state["package"]["sha256"])
        await events.publish(request_id, "stage", label="Waiting for approval")
        return {"approval_status": "pending"}

    async def approval_gate(self, state: GraphState) -> dict[str, Any]:
        """Only pauses. The value that resumes it is an id to look up, not a decision to trust."""
        answer = interrupt({"kind": "approval", "version_id": state["package"]["version_id"]})
        return {"approval_metadata": {"record_id": str(answer.get("record_id", ""))}}

    async def verify_approval(self, state: GraphState) -> dict[str, Any]:
        org, _ = ids(state)
        async with tenant_session(org) as session:
            record = await valid_record(session, state["approval_metadata"]["record_id"], state["package"])
            if record is None:
                audit.record(session, org, actor_kind="system", actor="workflow", action="approval.verify", target_kind="artifact_version",
                             target_id=state["package"]["version_id"], decision="refused")
                return {"approval_status": "invalid"}
            meta = {"record_id": str(record.id), "decision": record.decision, "comments": record.comments}
        if record.decision == "revise":
            return {"approval_status": "revise", "approval_metadata": meta,
                    "selected_agents": [{"agent": a, "feedback": [f"Reviewer asked: {record.comments or 'changes'}"]} for a in sorted(state["agent_findings"])],
                    "resolved_decisions": [],
                    # A person asked for another round, so automatic retry limits start again.
                    "retry_count": {k: -v for k, v in state.get("retry_count", {}).items()}}
        return {"approval_status": record.decision, "approval_metadata": meta}

    def after_approval(self, state: GraphState) -> str:
        return {"approved": "generate_implementation", "revise": "supervisor_plan", "rejected": "close_rejected"}.get(state["approval_status"], "prepare_approval")

    async def close_rejected(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        await store.set_stage(org, request_id, 6, "Rejected", status="rejected", completed_at=now())
        WORKFLOWS.labels("rejected").inc()
        return {"workflow_status": "rejected"}

    # --- After approval ---------------------------------------------------------------

    async def generate_implementation(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        await store.set_stage(org, request_id, 7, "Writing reference code", status="running")
        package = await self._package(state)
        failures = [f"{r['template']}: {r['output'][-600:]}" for r in state.get("security_test_results", []) if r["status"] == "failed"]
        policy = package["designs"].get("authorization")
        context = {"requirements": requirements(state), "policy": {"rego": policy["rego"]} if policy else {}, "design_summary": {a: x["summary"] for a, x in package["designs"].items()}}
        _, ref = await self.run_agent(org, request_id, "engineering", "Turn the approved design into tested reference code.", context, feedback=failures)
        return {"implementation_artifacts": ref}

    async def sandbox_test(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        await store.set_stage(org, request_id, 7, "Testing in the sandbox")
        package = await self._package(state)
        async with tenant_session(org) as session:
            files = (await store.load(session, state["implementation_artifacts"]))["files"]
        caller = gateway.Caller(org, request_id, "engineering")
        results: list[dict[str, Any]] = []
        for template, folder in (("policy", "policy/"), ("python", "app/"), ("terraform", "terraform/")):
            chosen = [{"path": f["path"].removeprefix(folder), "content": f["content"]} for f in files if f["path"].startswith(folder)]
            if chosen:
                job: JobResult = await gateway.call(caller, "sandbox.run_template", template=template, files=chosen)
                results.append(job.model_dump())
        approved = package["designs"].get("authorization", {}).get("rego")
        shipped = next((f["content"] for f in files if f["path"] == "policy/authz.rego"), None)
        results.append({"template": "approved policy is unchanged", "status": "passed" if approved == shipped else "failed",
                        "passed": int(approved == shipped), "failed": int(approved != shipped), "details": [], "output": ""})
        async with tenant_session(org) as session:
            ref = state["implementation_artifacts"]
            for r in results:
                session.add(m.PolicyTestResult(organization_id=org, request_id=request_id, artifact_version_id=uuid.UUID(ref["version_id"]), sha256=ref["sha256"],
                                               suite=f"sandbox: {r['template']}", status=r["status"], passed=r["passed"], failed=r["failed"], details=r["details"]))
        return {"security_test_results": results, "retry_count": {"implementation": 1} if any(r["status"] == "failed" for r in results) else {}}

    def after_sandbox(self, state: GraphState) -> str:
        statuses = {r["status"] for r in state["security_test_results"]}
        if statuses == {"passed"}:
            return "package"
        if "not completed" in statuses or used(state, "implementation") > LIMITS["implementation"]:
            return "escalate"
        return "generate_implementation"

    async def package(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        await store.set_stage(org, request_id, 8, "Writing the final package")
        package = await self._package(state)
        context = {"requirements": requirements(state), "design": {a: {"summary": x["summary"]} for a, x in package["designs"].items()}, "resolved_decisions": state.get("resolved_decisions", [])}
        advice, advice_ref = await self.run_agent(org, request_id, "advisory", "Write decision records, option scores and KPIs.", context)
        policy = package["designs"].get("authorization")
        async with tenant_session(org) as session:
            await session.execute(delete(m.ArchitectureDecisionRecord).where(m.ArchitectureDecisionRecord.request_id == request_id))
            session.add_all(m.ArchitectureDecisionRecord(organization_id=org, request_id=request_id, number=a["number"], title=a["title"], context=a["context"],
                                                         decision=a["decision"], consequences=a["consequences"]) for a in advice["decision_records"])
            release = {"design_package": state["package"], "security_assessment": state["security_assessment"], "implementation": state["implementation_artifacts"],
                       "advice": advice_ref, "approval_record": state["approval_metadata"]["record_id"], "tests": state["security_test_results"]}
            ref = await store.save_version(session, org, request_id, "release_package", "Final package", release, "workflow", "system")
            if policy:
                content = {"policy_id": policy["policy_id"], "rego": policy["rego"], "rego_sha256": sha256_of(policy["rego"]), "design_package": state["package"]}
                policy_ref = await store.save_version(session, org, request_id, "policy", policy["policy_id"], content, "workflow", "system")
                version_id = uuid.UUID(policy_ref["version_id"])
                exists = await session.scalar(select(m.PolicyArtifact.id).where(m.PolicyArtifact.artifact_version_id == version_id))
                if not exists:
                    session.add(m.PolicyArtifact(organization_id=org, request_id=request_id, artifact_version_id=version_id, title=policy["policy_id"],
                                                 summary=policy["change_note"], attributes={"status": "candidate"}))
                    checks = [{"name": f"Sandbox: {r['template']}", "status": r["status"], "detail": f"{r['passed']} passed, {r['failed']} failed"} for r in state["security_test_results"]]
                    await open_approval(session, org, request_id, policy_ref, "promotion", checks)
            row = await session.get_one(m.ArchitectureRequest, request_id)
            row.status, row.stage, row.stage_label, row.completed_at = "completed", STAGES, "Complete", now()
            audit.record(session, org, actor_kind="system", actor="workflow", action="request.completed", target_kind="request", target_id=request_id)
        WORKFLOWS.labels("completed").inc()
        await events.publish(request_id, "stage", label="Complete")
        return {"final_deliverables": ref, "workflow_status": "completed"}

    async def escalate(self, state: GraphState) -> dict[str, Any]:
        org, request_id = ids(state)
        reason = state.get("stop_reason") or _why(state)
        await stop(org, request_id, reason)
        return {"workflow_status": "needs_attention", "stop_reason": reason}


def _why(state: GraphState) -> str:
    if state.get("error_events"):
        last = state["error_events"][-1]
        return f"{last['agent']}: {last['error']}"
    for result in state.get("security_test_results", []):
        if result["status"] != "passed":
            return f"Sandbox check '{result['template']}' {result['status']}"
    policy = state.get("policy_validation_results", {})
    if policy.get("status") in ("failed", "not completed"):
        return f"Policy tests {policy['status']}: {policy.get('note', '')}".strip(": ")
    if state.get("security_passed") is False:
        return "Blocking security findings remain after the allowed redesigns"
    return "A retry limit was reached"


async def stop(org: uuid.UUID, request_id: uuid.UUID, reason: str) -> None:
    async with tenant_session(org) as session:
        await session.execute(update(m.ArchitectureRequest).where(m.ArchitectureRequest.id == request_id).values(status="needs_attention", stage_label="Needs attention", error=reason))
        audit.record(session, org, actor_kind="system", actor="workflow", action="request.stopped", target_kind="request", target_id=request_id, decision="stopped", reason=reason)
    WORKFLOWS.labels("needs_attention").inc()
    await events.publish(request_id, "stage", label="Needs attention")


async def open_approval(session: Any, org: uuid.UUID, request_id: uuid.UUID, ref: store.Ref, purpose: str, checks: list[dict[str, Any]]) -> None:
    """Withdraw older pending requests for the same purpose, then ask about this exact version."""
    await session.execute(
        update(m.ApprovalRequest)
        .where(m.ApprovalRequest.request_id == request_id, m.ApprovalRequest.purpose == purpose, m.ApprovalRequest.status == "pending")
        .values(status="superseded")
    )
    session.add(m.ApprovalRequest(organization_id=org, request_id=request_id, artifact_version_id=uuid.UUID(ref["version_id"]), purpose=purpose, checks=checks,
                                  expires_at=now() + timedelta(hours=settings().approval_request_hours)))


async def valid_record(session: Any, record_id: str, ref: store.Ref) -> m.ApprovalRecord | None:
    """Trust nothing from the message: read the record, then recompute the hash of the stored content."""
    try:
        record = await session.get(m.ApprovalRecord, uuid.UUID(record_id))
    except ValueError:
        return None
    if record is None or str(record.artifact_version_id) != ref["version_id"]:
        return None
    version = await session.get_one(m.ArtifactVersion, record.artifact_version_id)
    if not record.artifact_sha256 == version.sha256 == ref["sha256"] == sha256_of(version.content):
        return None
    if record.decision == "approved" and (record.valid_until is None or record.valid_until < now()):
        return None
    return record
