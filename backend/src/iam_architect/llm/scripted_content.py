"""Prepared answers for the scripted model. Everything here is synthetic."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from iam_architect.validators.waves import order_waves

Json = dict[str, Any]

DOMAIN_WORDS: dict[str, tuple[str, str]] = {
    "authentication": (r"passwordless|passkey|fido|webauthn|mfa|authenticat|sign-?in|login|oidc|saml|federat|recovery",
                       "The request covers how people sign in."),
    "authorization": (r"authoriz|rbac|abac|least privilege|separation of duties|fine-grained|policy|access decision|access(?:ing)? (?:enterprise )?(?:apis|databases)",
                      "The request covers who may do what."),
    "governance": (r"governance|joiner|mover|leaver|lifecycle|provision|certification|access review|entitlement|scim|orphan",
                   "The request covers how access is granted, reviewed and removed."),
    "nonhuman": (r"\bagents?\b|non-human|workload|service account|machine identit|autonomous|bot\b|certificate rotation|secret handling",
                 "The request includes software or AI agents that need their own identity."),
    "pam_pki": (r"privileged|\bpam\b|\bpki\b|certificate|break-glass|secret|key rotation|vault",
                "The request covers administrators, certificates or secrets."),
    "modernization": (r"legacy|ldap|migrat|moderniz|existing environment|custom session|decommission",
                      "The request includes existing systems that must move."),
}
ENTERPRISE = re.compile(r"target-state|target state|enterprise-wide|enterprise iam", re.I)
ALL_DESIGN = ["architecture", *DOMAIN_WORDS]


def _count(text: str, pattern: str) -> str | None:
    match = re.search(rf"(\d[\d,]*)\s+(?:[\w-]+\s+){{0,2}}(?:{pattern})", text, re.I)
    return match.group(1) if match else None


@dataclass(frozen=True)
class Brief:
    text: str
    requirements: list[Json] = field(default_factory=list)
    sources: list[Json] = field(default_factory=list)
    feedback: list[str] = field(default_factory=list)
    context: Json = field(default_factory=dict)

    @classmethod
    def from_context(cls, context: Json, feedback: list[str]) -> "Brief":
        answers = " ".join(a.get("answer", "") for a in context.get("clarifications", []))
        return cls(
            text=f"{context.get('request', '')} {answers}".strip(),
            requirements=context.get("requirements", []),
            sources=context.get("sources", []),
            feedback=feedback,
            context=context,
        )

    def has(self, pattern: str) -> bool:
        return re.search(pattern, self.text, re.I) is not None

    def keys(self, pattern: str) -> list[str]:
        """Requirement keys whose text matches, so that links are real rather than decorative."""
        return [r["key"] for r in self.requirements if re.search(pattern, r["text"], re.I)]

    def cite(self, *wanted: str) -> list[Json]:
        """Cite only sources that retrieval actually returned to this agent."""
        for source_id in wanted:
            for source in self.sources:
                if source["source_id"] == source_id:
                    # rec() keeps only the section that fits the recommendation best.
                    return [s for s in self.sources if s["source_id"] == source_id]
        return [{"kind": "assumption", "note": "Common practice; no matching source was retrieved."}]

    @property
    def workforce(self) -> str:
        return _count(self.text, "employees|associates|workforce|staff|people") or "an unstated number of"

    @property
    def stores(self) -> str:
        return _count(self.text, "retail locations|stores|locations") or "multiple"

    @property
    def wants_sms(self) -> bool:
        return self.has(r"\bsms\b|text message") and not self.has(r"(?:no|without|avoid|not)\s+(?:use\s+)?(?:sms|text message)")


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower())}


def rec(key: str, statement: str, rationale: str, requirement_keys: list[str], evidence: list[Json],
        confidence: str = "high") -> Json:
    if "text" in evidence[0]:
        wanted = _words(f"{statement} {rationale}")
        best = max(evidence, key=lambda s: len(wanted & _words(f"{s['section']} {s['text']}")))
        evidence = [{"kind": "source", "source_id": best["source_id"], "section": best["section"], "note": ""}]
    return {"key": key, "statement": statement, "rationale": rationale, "requirement_keys": requirement_keys,
            "evidence": evidence, "confidence": confidence}


def risk(title: str, likelihood: str, impact: str, mitigation: str) -> Json:
    return {"title": title, "likelihood": likelihood, "impact": impact, "mitigation": mitigation}


# --- Supervisor -------------------------------------------------------------------


def classification(b: Brief) -> Json:
    matched = [(d, reason) for d, (pattern, reason) in DOMAIN_WORDS.items() if b.has(pattern)]
    if b.has(ENTERPRISE.pattern):
        named = dict(matched)
        matched = [(d, named.get(d, "A target state covers every identity domain, including this one.")) for d in DOMAIN_WORDS]
    domains = [{"domain": "architecture", "reason": "Every design needs an overall target state and boundaries."}]
    domains += [{"domain": d, "reason": reason} for d, reason in matched]

    sentences = [s.strip(" .") for s in re.split(r"(?<=[.;!?])\s+|\s*;\s*", b.text) if len(s.strip(" .")) > 12]
    business: list[Json] = []
    technical: list[Json] = []
    tech_words = r"oauth|oidc|saml|ldap|api|token|certificate|protocol|scim|cloud|workload|agent|passkey|webauthn|legacy"
    for sentence in sentences[:12]:
        target, prefix = (technical, "TR") if re.search(tech_words, sentence, re.I) else (business, "BR")
        target.append({"key": f"{prefix}-{len(target) + 1:02d}", "text": sentence})

    missing = []
    if len(b.text.split()) < 8:
        missing.append("Which people or systems need access, and roughly how many?")
    if any(d == "nonhuman" for d, _ in matched) and b.has(r"\bagents?\b") and not b.has(r"autonomous|on behalf|delegat|own authority|both|named"):
        missing.append("Do these agents act for a named person, on their own authority, or both?")

    first = re.split(r"[.:;!?\n]", b.context.get("request", b.text))[0]
    title = re.sub(r"^(?:please\s+)?(?:design|create|build|generate|plan)\s+(?:(?:an?|the|our)\s+)?", "", first, flags=re.I)
    title = re.split(r"\s+(?:using|supporting|across|that|because|with|accessing)\s+|,\s+(?:an?|the|where|which)\s", title)[0]
    title = re.sub(r"\s+\S*$", "", title[:72]) if len(title) > 72 else title
    title = title.strip(" ,") or "Identity architecture"
    constraints = [c for p, c in [
        (r"shared device", "Shared devices are used"), (r"hybrid", "Cloud and on-premises systems must coexist"),
        (r"legacy|ldap", "Legacy applications stay in service during migration"),
        (r"regulat|audit|sox|pci", "Audit evidence is required"),
    ] if b.has(p)]
    return {"title": title[0].upper() + title[1:], "domains": domains, "business_requirements": business,
            "technical_requirements": technical, "constraints": constraints, "missing": missing}


TASKS = {
    "architecture": "Define the target state, trust boundaries and roadmap.",
    "authentication": "Design sign-in, sessions, federation and recovery for each population.",
    "authorization": "Write the access model and a tested Rego policy.",
    "governance": "Design joiner, mover, leaver, reviews and separation of duties.",
    "nonhuman": "Design identity, delegation and shutdown for software and AI agents.",
    "pam_pki": "Design privileged access, certificates and secrets.",
    "modernization": "Plan migration waves for existing applications.",
}


def plan(b: Brief) -> Json:
    affected = b.context.get("affected_agents") or [d["domain"] for d in b.context["domains"]]
    reasons = {d["domain"]: d["reason"] for d in b.context["domains"]}
    return {"agents": [{"agent": a, "reason": "Asked to correct its design." if b.feedback else reasons.get(a, "Required."),
                        "task": TASKS[a]} for a in affected if a in TASKS]}


def reconciliation(b: Brief) -> Json:
    resolved = []
    for conflict in b.context["conflicts"]:
        options = conflict["options"]
        numeric = [o for o in options if o["value"].isdigit()]
        chosen = min(numeric, key=lambda o: int(o["value"])) if len(numeric) == len(options) else options[0]
        others = ", ".join(f"{o['agent']} proposed {o['value']}" for o in options if o is not chosen)
        resolved.append({"key": conflict["key"], "value": chosen["value"],
                         "reason": f"The stricter value applies to everyone. {others}."})
    return {"resolved": resolved}


# --- Design specialists -----------------------------------------------------------


def architecture(b: Brief) -> Json:
    domains = [{"name": "Workforce", "population": f"{b.workforce} associates across {b.stores} locations",
                "identity_provider": "Workforce identity provider", "directory": "Cloud directory fed by HR", "assurance": "AAL2, AAL3 for administrators"}]
    if b.has("customer"):
        domains.append({"name": "Customers", "population": "Online and in-store customers", "identity_provider": "Customer identity provider",
                        "directory": "Separate customer directory", "assurance": "AAL1 to browse, AAL2 to pay or change details"})
    if b.has("supplier|partner|vendor"):
        domains.append({"name": "Suppliers and partners", "population": f"{_count(b.text, 'suppliers|partners') or 'External'} organisations",
                        "identity_provider": "Their own provider through a federation broker", "directory": "Sponsored guest records", "assurance": "Set in the federation agreement"})
    if b.has(r"agent|workload|service|api"):
        domains.append({"name": "Workloads and AI agents", "population": f"{_count(b.text, 'agents') or 'All'} software identities",
                        "identity_provider": "SPIFFE workload identity issuer", "directory": "Agent registry with a named owner", "assurance": "Attested, short-lived credentials"})
    nodes = "\n".join(f'  d{i}["{d["name"]}"] --> idp{i}["{d["identity_provider"]}"] --> api' for i, d in enumerate(domains))
    roadmap = [
        {"name": "Foundation", "start_quarter": 1, "quarters": 2, "outcomes": ["Authoritative source agreed", "Workforce provider live", "Decision logging on"]},
        {"name": "Passwordless workforce", "start_quarter": 2, "quarters": 3, "outcomes": ["Administrators first, then stores", "Passwords removed from primary sign-in"], "depends_on": ["Foundation"]},
        {"name": "Central authorization", "start_quarter": 3, "quarters": 4, "outcomes": ["Priority APIs use the policy decision point"], "depends_on": ["Foundation"]},
        {"name": "Workload and agent identity", "start_quarter": 4, "quarters": 4, "outcomes": ["Agent registry", "Stored service credentials retired"], "depends_on": ["Central authorization"]},
        {"name": "Legacy retirement", "start_quarter": 5, "quarters": 6, "outcomes": ["LDAP and custom sessions switched off"], "depends_on": ["Passwordless workforce"]},
    ]
    return {
        "summary": f"One identity fabric with separate domains for {', '.join(d['name'][0].lower() + d['name'][1:] for d in domains)}. Each domain signs in differently, and every request reaches the same policy decision point.",
        "current_state": ["Several directories hold overlapping accounts (assumed)", "Applications make their own access decisions (assumed)",
                          "LDAP and SAML applications remain in service" if b.has("ldap|saml|legacy") else "Most applications already support modern protocols (assumed)"],
        "principles": ["Verify every request; network location grants nothing", "One authoritative source for each identity",
                       "Short-lived, audience-bound credentials", "Central policy, local enforcement", "People approve security-sensitive changes"],
        "domains": domains,
        "trust_boundaries": [
            {"name": "Device to identity provider", "crossing": "Sign-in", "control": "Phishing-resistant authenticator and device signal"},
            {"name": "Application to API", "crossing": "Access token", "control": "Issuer, audience, expiry and policy check"},
            {"name": "Partner to enterprise", "crossing": "Federated assertion", "control": "Signed metadata, sponsored guest record, limited scope"},
            {"name": "Workload to workload", "crossing": "Mutual TLS or JWT-SVID", "control": "Attested identity and explicit policy"}],
        "federation_patterns": ["OIDC with PKCE for new applications", "SAML through the broker until retired", "Inbound partner federation with just-in-time guest records"],
        "roadmap": roadmap,
        "recommendations": [
            rec("ARC-1", "Keep customer, workforce, partner and workload identities in separate domains.",
                "A compromise or configuration error in one population then does not reach the others.", b.keys("customer|supplier|partner|enterprise|employee|associate"), b.cite("NORTHSTAR-REF", "NIST-800-207")),
            rec("ARC-2", "Send every access decision to a central policy decision point with enforcement next to each resource.",
                "Separating decision from enforcement makes rules testable and consistent.", b.keys("api|authoriz|application|access"), b.cite("NIST-800-207")),
            rec("ARC-3", "Deliver in overlapping stages that each reduce risk by themselves.",
                "A single cut-over across this many locations could not be rolled back.", b.keys("roadmap|migrat|legacy|strategy|architecture"), b.cite("NORTHSTAR-REF"), "medium"),
            *([rec("ARC-4", "Keep identity records and logs in the region where they were collected, and share only pseudonymous identifiers between regions.",
                   "Central policy still works, because decisions need attributes from one region at a time.", b.keys("region|residen"), b.cite("NORTHSTAR-REF"), "medium")]
              if b.has(r"residen|stay in (?:the|their) region") else [])],
        "decisions": [{"key": "access_token_minutes", "value": "10", "reason": "Balances revocation speed against load on the provider."}],
        "assumptions": ["HR data is accurate enough to be the workforce source", "Stores keep working if the wide-area network fails for short periods"],
        "open_questions": ["Which regions have data residency rules?", *(f for f in b.feedback if f.startswith("Reviewer asked:"))],
        "risks": [risk("The identity provider becomes a single point of failure", "low", "high", "Run it in two regions, test failover, keep break-glass accounts")],
        "diagrams": [{"name": "target-state", "title": "Target state", "mermaid": f'flowchart LR\n{nodes}\n  api["APIs and applications"] --> pdp{{{{"Policy decision point"}}}}\n  pdp --> log[("Decision log")]'}],
    }


def authentication(b: Brief) -> Json:
    fix = any("sms_otp" in f or "DR02" in f for f in b.feedback)
    fallback = ["sms_otp"] if b.wants_sms and not fix else []
    methods = [
        {"population": "Store associates on shared devices", "credential": "security_key", "assurance": "AAL2", "shared_device": True, "fallbacks": fallback,
         "session_max_minutes": 600, "idle_minutes": 10, "recovery": "Manager-witnessed re-enrolment with a one-time pass valid for 15 minutes",
         "how_it_works": "The associate taps a FIDO2 badge and enters a PIN. The key never leaves the badge, so nothing personal stays on the device. Removing the badge ends the session."},
        {"population": "Corporate staff on managed laptops", "credential": "platform_passkey", "assurance": "AAL2", "shared_device": False, "fallbacks": ["second_registered_authenticator"],
         "session_max_minutes": 720, "idle_minutes": 60, "recovery": "Second registered authenticator, then help-desk identity proofing",
         "how_it_works": "A passkey bound to the laptop is unlocked by biometric or PIN. A security key is registered as a backup on day one."},
        {"population": "Privileged administrators", "credential": "security_key", "assurance": "AAL3", "shared_device": False, "fallbacks": ["second_registered_authenticator"],
         "session_max_minutes": 240, "idle_minutes": 15, "recovery": "Supervised in-person re-proofing",
         "how_it_works": "A device-bound hardware key with user verification, used only from a managed device."}]
    if b.has("customer"):
        methods.append({"population": "Customers", "credential": "synced_passkey", "assurance": "AAL2", "shared_device": False, "fallbacks": [], "session_max_minutes": 1440, "idle_minutes": 60,
                        "recovery": "Verified contact, risk checks and a waiting period before sensitive actions", "how_it_works": "A passkey synced by the customer's own platform, with user verification checked on every sign-in."})
    if b.has("supplier|partner|vendor"):
        methods.append({"population": "Suppliers and partners", "credential": "partner_federation", "assurance": "AAL2", "shared_device": False, "fallbacks": ["passkey"], "session_max_minutes": 480, "idle_minutes": 30,
                        "recovery": "Handled by the partner organisation; sponsors confirm the person", "how_it_works": "Partners sign in at their own provider. Small suppliers without one use a passkey here."})
    federation = [{"party": "New web and mobile applications", "protocol": "OIDC", "notes": "Authorization code with PKCE"}]
    if b.has("saml|legacy|partner|supplier"):
        federation.append({"party": "Legacy and partner applications", "protocol": "SAML 2.0", "notes": "Signed assertions through the broker, short validity, audience restriction"})
    return {
        "summary": "Phishing-resistant sign-in for every population. On shared devices the credential travels with the person, and recovery is as strong as sign-in.",
        "methods": methods, "oauth_flows": ["authorization_code_pkce", "client_credentials", "token_exchange"], "federation": federation,
        "device_trust": ["Managed devices prove enrolment with a device certificate", "Shared devices run in kiosk mode and clear state between users", "Personal phones never reach administrative functions"],
        "lost_device": ["Associate reports the loss; the manager disables the badge", "All sessions and tokens for that credential end", "A replacement is enrolled with a witness, and both events are audited"],
        "recommendations": [
            rec("AUT-1", "Give store associates a FIDO2 badge with a PIN instead of a passkey stored on the shared device.", "A shared device must not hold personal credentials, and the badge works on any till.",
                b.keys("shared|associate|store|retail|passwordless|employee"), b.cite("NIST-800-63B-4", "WEBAUTHN")),
            rec("AUT-2", "Require device-bound keys for administrators and allow synced passkeys only up to AAL2.", "AAL3 needs a private key that cannot be exported, which a synced passkey cannot offer.",
                b.keys("phishing|privileged|mfa|passwordless|authenticat"), b.cite("NIST-800-63B-4")),
            rec("AUT-3", "Use only authorization code with PKCE for people, and remove the implicit and password flows.", "Those flows expose tokens or passwords and are advised against by current best practice.",
                b.keys("oidc|oauth|saml|application|api|federat"), b.cite("RFC-9700"))],
        "decisions": [{"key": "access_token_minutes", "value": "5", "reason": "Short enough that ending a session takes effect quickly."}],
        "assumptions": ["Associates can carry a badge", "Tills support NFC or USB readers"],
        "open_questions": ["How are shifts recorded, so that sessions can end with the shift?"],
        "risks": [risk("Recovery becomes the easiest way in", "medium", "high", "Witnessed recovery, rate limits, alerts to the account owner"),
                  risk("Badge shared between associates", "medium", "medium", "PIN per badge, idle limit, spot checks")],
        "diagrams": [{"name": "shared-device-sign-in", "title": "Sign-in on a shared device", "mermaid": "sequenceDiagram\n  actor A as Associate\n  participant D as Shared device\n  participant I as Identity provider\n  participant S as Store API\n  A->>D: Tap badge\n  D->>I: Start sign-in with PKCE\n  I->>D: WebAuthn challenge\n  A->>D: Enter PIN\n  D->>I: Signed assertion\n  I->>D: Short-lived token\n  D->>S: Request with token\n  S-->>D: Stock for this store\n  A->>D: Remove badge\n  D->>I: End session"}],
    }


REGO = '''# Generated by the authorization agent. Tested by human-written invariants before approval.
package retail.authz

policy_id := "{policy_id}"

default decision := {{"allow": false, "reasons": ["no rule allows this"]}}

decision := {{"allow": true, "reasons": []}} if {{
	granted
	count(denied) == 0
}}

decision := {{"allow": false, "reasons": sort(denied)}} if count(denied) > 0

granted if {{
	"store_associate" in input.subject.roles
	input.subject.type == "user"
	input.action == "inventory.read"
	input.resource.store == input.subject.store
}}

granted if {{
	"store_manager" in input.subject.roles
	input.subject.type == "user"
	input.action in {{"inventory.read", "inventory.adjust", "report.read", "order.create"}}{region}
}}

granted if {{
	"finance_approver" in input.subject.roles
	input.subject.type == "user"
	input.action == "order.approve"
	input.resource.region == input.subject.region
}}

granted if {{
	"supplier" in input.subject.roles
	input.subject.type == "user"
	input.action == "order.read"
	input.resource.supplier_id == input.subject.supplier_id
}}

granted if {{
	"privileged_admin" in input.subject.roles
	input.subject.type == "user"
	input.action == "config.change"
	input.subject.assurance == "AAL3"
	input.context.managed_device
	input.context.change_ticket != ""
}}

granted if {{
	input.subject.type == "agent"
	some scope in input.agent.scopes
	input.action in scope.actions
	input.resource.type == scope.resource
	input.resource.store in scope.stores
}}

denied contains "different tenant" if input.subject.tenant != input.resource.tenant

denied contains "tenant missing" if not input.subject.tenant

denied contains "tenant missing" if not input.resource.tenant

denied contains "changing stock needs a managed device" if {{
	input.action == "inventory.adjust"
	not input.context.managed_device
}}

denied contains "separation of duties: you created this order" if {{
	input.action == "order.approve"
	input.resource.created_by == input.subject.id
}}

denied contains "separation of duties: conflicting roles" if {{
	input.action in {{"order.create", "order.approve"}}
	{{"store_manager", "finance_approver"}} & {{r | some r in input.subject.roles}} == {{"store_manager", "finance_approver"}}
}}

denied contains "agent is not active" if {{
	input.subject.type == "agent"
	object.get(input, ["agent", "status"], "unknown") != "active"
}}

denied contains "agent registration expired" if {{
	input.subject.type == "agent"
	time.parse_rfc3339_ns(input.agent.expires_at) < time.now_ns()
}}

denied contains "agent identity does not match its registration" if {{
	input.subject.type == "agent"
	object.get(input, ["agent", "spiffe_id"], "none") != input.subject.id
}}
'''


def authorization(b: Brief) -> Json:
    tested = [f for f in b.feedback if "test_inv" in f]
    region = "\n\tinput.resource.region == input.subject.region" if tested else ""
    return {
        "summary": "Roles grant the action, attributes limit where it applies, and explicit denials always win. Associates see their own store, managers their region, suppliers their own orders and agents only what they were delegated.",
        "roles": [
            {"name": "store_associate", "description": "Works in one store", "permissions": ["inventory.read"]},
            {"name": "store_manager", "description": "Runs stores in one region", "permissions": ["inventory.read", "inventory.adjust", "report.read", "order.create"]},
            {"name": "finance_approver", "description": "Approves orders created by others", "permissions": ["order.approve"]},
            {"name": "supplier", "description": "External company user", "permissions": ["order.read"]},
            {"name": "privileged_admin", "description": "Changes store systems under a change ticket", "permissions": ["config.change"]}],
        "attributes": [
            {"name": "subject.store and subject.region", "source": "HR through provisioning", "used_for": "Limiting where a role applies"},
            {"name": "subject.assurance", "source": "acr claim from the identity provider", "used_for": "Requiring AAL3 for administrators"},
            {"name": "context.managed_device", "source": "Device management", "used_for": "Protecting stock and configuration changes"},
            {"name": "agent.scopes and agent.status", "source": "Agent registry", "used_for": "Delegated limits and immediate shutdown"}],
        "enforcement_points": ["API gateway for coarse checks", "Each service for resource-level checks", "Database row security as the final layer"],
        "policy_id": "northstar-generated-v2" if tested else "northstar-generated-v1",
        "rego": REGO.format(policy_id="northstar-generated-v2" if tested else "northstar-generated-v1", region=region),
        "change_note": "Store managers are now limited to their own region, after the cross-region invariant failed." if tested else "First draft.",
        "recommendations": [
            rec("AZN-1", "Combine roles for the action with attributes for the scope.", "Roles alone would need one role per store. Attributes alone are hard to review.",
                b.keys("rbac|abac|authoriz|least|fine-grained|api"), b.cite("OPA", "NIST-800-207")),
            rec("AZN-2", "Make explicit denials win over any grant.", "Separation of duties and revocation must hold even when another role would allow the action.",
                b.keys("separation|duties|governance|privileged|authoriz"), b.cite("OPA", "NORTHSTAR-REF")),
            rec("AZN-3", "Treat an unavailable or malformed decision as a denial.", "Failing open would turn an outage into an access breach.", b.keys("api|access|contextual|authoriz"), b.cite("OPA", "NIST-800-207"))],
        "decisions": [], "assumptions": ["Region and store attributes are kept current by provisioning"], "open_questions": [],
        "risks": [risk("Stale attributes grant access after a transfer", "medium", "high", "Update on the mover event and keep tokens short-lived")],
        "diagrams": [{"name": "decision-flow", "title": "Authorization decision", "mermaid": 'flowchart LR\n  r["Request"] --> e["Enforcement point"] --> p{{"Policy decision point"}}\n  p --> a["Attributes and registry"]\n  p -->|allow| s["Service"]\n  p -->|deny with reason| x["403"]\n  p --> l[("Decision log")]'}],
    }


def governance(b: Brief) -> Json:
    return {
        "summary": "Access follows employment. HR events drive provisioning by SCIM, movers lose old access first, and leavers lose everything within 15 minutes.",
        "authoritative_sources": ["HR system for associates", "Supplier management for partner staff", "Agent registry for AI agents"],
        "lifecycle": [
            {"event": "joiner", "trigger": "HR start date", "target_minutes": 60, "steps": ["Create the identity", "Grant birthright access from job and store", "Issue the badge with a witness"]},
            {"event": "mover", "trigger": "Job, store or region change", "target_minutes": 60, "steps": ["Remove access tied to the old job", "Check separation of duties", "Grant access for the new job"]},
            {"event": "leaver", "trigger": "HR end date or urgent notice", "target_minutes": 15, "steps": ["Disable the account", "End sessions and revoke credentials", "Reassign or suspend AI agents the person owned", "Record the evidence"]}],
        "leaver_sla_minutes": 15,
        "sod_rules": [
            {"name": "Order creation and approval", "conflicting": ["order.create", "order.approve"], "exception": "None"},
            {"name": "User administration and audit", "conflicting": ["account administration", "audit review"], "exception": "Time-limited, approved by security"}],
        "reviews": [{"scope": "Privileged access", "frequency": "Every month", "reviewer": "Security"}, {"scope": "Store manager access", "frequency": "Every quarter", "reviewer": "Regional director"},
                    {"scope": "AI agent permissions", "frequency": "Every quarter", "reviewer": "Agent owner and security"}],
        "scim_mappings": [{"source": "employee.id", "target": "externalId"}, {"source": "employee.job_code", "target": "groups"}, {"source": "employee.store", "target": "store attribute"}],
        "orphan_handling": ["Compare application accounts with HR every day", "Disable accounts with no matching person", "Investigate before deletion"],
        "recommendations": [
            rec("GOV-1", "Let HR events create, change and remove access automatically through SCIM.", "Manual tickets leave access in place after people move or leave.", b.keys("joiner|mover|leaver|lifecycle|governance|provision|scim"), b.cite("SCIM", "NORTHSTAR-REF")),
            rec("GOV-2", "Remove old access before granting new access when someone moves.", "Adding first creates a window in which conflicting duties are held together.", b.keys("mover|separation|entitlement|governance"), b.cite("NORTHSTAR-REF", "NIST-CSF-2")),
            rec("GOV-3", "Review high-risk access more often than ordinary access.", "Reviewing everything at once leads to approval without reading.", b.keys("review|certification|governance|access"), b.cite("NIST-CSF-2"), "medium")],
        "decisions": [], "assumptions": ["HR can send events within minutes"], "open_questions": ["Who sponsors supplier staff when a buyer leaves?"],
        "risks": [risk("Late HR data leaves a former associate with access", "medium", "high", "Urgent leaver route for managers, plus daily reconciliation")],
        "diagrams": [{"name": "lifecycle", "title": "Identity lifecycle", "mermaid": 'flowchart LR\n  hr[("HR events")] --> j["Joiner"] & m["Mover"] & l["Leaver"]\n  j & m --> s{"SoD check"} --> p["Provision by SCIM"]\n  l --> d["Disable, end sessions, reassign agents"]\n  p & d --> a[("Evidence")]'}],
    }


def nonhuman(b: Brief) -> Json:
    count = _count(b.text, "agents") or "Each of the"
    for_person = b.has(r"on behalf|delegat|named|both")
    return {
        "summary": f"{count} agents get individual, attested identities with a named owner, narrow scope and expiry. None share an identity, and one switch stops any of them.",
        "agent_classes": [
            {"name": "Stock replenishment agent", "purpose": "Reads stock and proposes orders", "owner_role": "Regional inventory lead", "identity_pattern": "spiffe://northstar.example/agent/<name>", "shared_identity": False,
             "credential": "Attested SVID exchanged for a short-lived access token", "credential_ttl_minutes": 5, "delegation": "Token names the person and the agent" if for_person else "Own authority within the registered scope", "allowed": ["inventory.read for assigned stores"]},
            {"name": "Customer support assistant", "purpose": "Answers order questions", "owner_role": "Customer service lead", "identity_pattern": "spiffe://northstar.example/agent/<name>", "shared_identity": False,
             "credential": "Attested SVID exchanged for a short-lived access token", "credential_ttl_minutes": 5, "delegation": "Acts only for the signed-in customer", "allowed": ["order.read for that customer"]},
            {"name": "Internal service", "purpose": "Calls other services", "owner_role": "Service team lead", "identity_pattern": "spiffe://northstar.example/service/<name>", "shared_identity": False,
             "credential": "X.509 SVID for mutual TLS", "credential_ttl_minutes": 60, "delegation": "None", "allowed": ["Named routes only"]}],
        "token_exchange": ["The agent proves its identity with an attested JWT-SVID", "The identity provider issues a token for one audience and scope", "For delegated work the token names the person as subject and the agent as actor"],
        "kill_switch": ["Setting the registry status to revoked denies the next request", "Deleting the workload entry stops new credentials", "Existing tokens expire within five minutes", "An owner leaving suspends the agent"],
        "audit_fields": ["agent identity", "person represented", "action and resource", "policy version", "decision and reason", "trace id"],
        "recommendations": [
            rec("NHI-1", "Give every agent its own attested workload identity and forbid shared service accounts.", "A shared identity makes it impossible to limit, trace or stop one agent.", b.keys("agent|workload|autonomous|non-human"), b.cite("SPIFFE", "OWASP-ASI")),
            rec("NHI-2", "Check the agent registry on every decision, not only when a token is issued.", "Revocation then takes effect on the next request instead of at token expiry.", b.keys("agent|secure|autonomous"), b.cite("OWASP-ASI", "NORTHSTAR-REF")),
            rec("NHI-3", "Use token exchange so that delegated work names both the person and the agent.", "Impersonation hides who acted.", b.keys("agent|api|delegat|identit"), b.cite("RFC-8693"))],
        "decisions": [{"key": "access_token_minutes", "value": "5", "reason": "Limits the use of a stolen agent token."}],
        "assumptions": ["Agents run in containers that can be attested"], "open_questions": ["Which agents may act with no person present?"],
        "risks": [risk("An agent is tricked into misusing access it legitimately has", "high", "high", "Narrow scope, approval for high-impact actions, anomaly alerts")],
        "diagrams": [{"name": "agent-access", "title": "How an agent gets access", "mermaid": 'flowchart LR\n  a["AI agent"] -->|attestation| s["Workload identity issuer"]\n  a -->|JWT-SVID| i["Identity provider"]\n  i -->|short-lived token| a\n  a --> api["API"] --> p{{"Policy decision point"}}\n  p --> r[("Agent registry")]'}],
    }


def pam_pki(b: Brief) -> Json:
    return {
        "summary": "No standing administrator access. Elevation is approved, time-limited and recorded. Workload certificates live for hours and renew themselves.",
        "standing_privilege": False,
        "jit": {"max_minutes": 60, "approver": "System owner; a second person for production", "conditions": ["AAL3 sign-in", "Managed device", "Open change ticket"]},
        "break_glass": {"accounts": 2, "storage": "Hardware keys in two separate safes", "alerting": True, "review_hours": 24},
        "certificates": [
            {"name": "Offline root", "kind": "root", "ttl_hours": 87600, "renewal": "Key ceremony with two custodians"},
            {"name": "Issuing authority", "kind": "issuing", "ttl_hours": 8760, "renewal": "Planned overlap of 90 days"},
            {"name": "Workload identity", "kind": "workload", "ttl_hours": 1, "renewal": "Automatic at half of its lifetime"},
            {"name": "Internal server", "kind": "server", "ttl_hours": 720, "renewal": "Automatic at two thirds of its lifetime"}],
        "secrets": ["Prefer workload identity to stored secrets", "Issue database credentials on demand with a one-hour life", "Rotate anything that must be stored and alert on its use"],
        "recommendations": [
            rec("PAM-1", "Replace standing administrator accounts with approved elevation of 60 minutes or less.", "A stolen administrator session is then worth little.", b.keys("privileged|admin|governance|pam"), b.cite("NIST-800-207", "NORTHSTAR-REF")),
            rec("PAM-2", "Issue workload certificates that last one hour and renew automatically.", "Short lifetimes reduce dependence on revocation, which often fails quietly.", b.keys("certificate|workload|pki|cloud|secret"), b.cite("SPIFFE")),
            rec("PAM-3", "Keep two monitored break-glass accounts outside normal sign-in.", "They are needed when the identity provider itself is down.", b.keys("emergency|break-glass|recovery|privileged"), b.cite("NORTHSTAR-REF"), "medium")],
        "decisions": [], "assumptions": ["A hardware security module or cloud key service is available for the issuing authority"], "open_questions": [],
        "risks": [risk("Break-glass accounts are used for convenience", "medium", "high", "Alert on every use and review within a day")],
        "diagrams": [{"name": "elevation", "title": "Just-in-time elevation", "mermaid": 'flowchart LR\n  a["Administrator"] -->|AAL3 and ticket| r["Elevation request"] --> o{"Owner approves?"}\n  o -->|yes| j["Access for 60 minutes"] --> e["Automatic removal"]\n  o -->|no| x["Denied"]\n  j --> l[("Session record")]'}],
    }


LEGACY_APPS = [
    {"name": "Corporate LDAP directory", "protocol": "LDAP", "criticality": "high", "complexity": "high", "pattern": "Synchronise, then retire last", "depends_on": ["Warehouse management", "Store scheduling"]},
    {"name": "Supplier portal", "protocol": "SAML 2.0", "criticality": "high", "complexity": "medium", "pattern": "Move behind the federation broker, then OIDC", "depends_on": []},
    {"name": "Warehouse management", "protocol": "LDAP bind", "criticality": "high", "complexity": "high", "pattern": "Identity-aware proxy, then OIDC at the next upgrade", "depends_on": ["Store scheduling"]},
    {"name": "Store scheduling", "protocol": "Custom sessions", "criticality": "medium", "complexity": "medium", "pattern": "Replace the session layer with OIDC", "depends_on": []},
    {"name": "Finance reporting", "protocol": "SAML 2.0", "criticality": "medium", "complexity": "low", "pattern": "Change configuration to the new provider", "depends_on": []},
]


def modernization(b: Brief) -> Json:
    groups = order_waves(LEGACY_APPS)
    names = ["Simple federation changes", "Proxy and session replacement", "Directory retirement"]
    return {
        "summary": f"{len(LEGACY_APPS)} representative applications move in {len(groups)} waves ordered by dependency. Old and new sign-in run side by side, and the LDAP directory is retired last.",
        "applications": LEGACY_APPS,
        "waves": [{"number": i + 1, "name": names[i], "applications": g, "weeks": 8 + 4 * i,
                   "rollback": "Switch the application back to its previous provider; both stay configured for 30 days" if i < 2 else "Restore the read-only directory replica, kept for 90 days",
                   "exit_criteria": ["Sign-in success at or above the previous level for two weeks", "No open high-risk findings"] + (["No LDAP queries for 30 days"] if i == 2 else [])} for i, g in enumerate(groups)],
        "coexistence": ["One session across old and new applications through the broker", "One-way directory synchronisation from the new source", "An identity-aware proxy for applications that cannot change"],
        "decommissioning": ["Watch for remaining queries", "Block new connections", "Archive the evidence", "Remove servers and service accounts"],
        "recommendations": [
            rec("MOD-1", "Move applications in dependency order and retire the directory last.", "Switching off LDAP earlier would break systems that still bind to it.", b.keys("ldap|legacy|migrat|existing|moderniz"), b.cite("NORTHSTAR-REF")),
            rec("MOD-2", "Use an identity-aware proxy where an application cannot be changed.", "It adds modern sign-in without touching old code. It does not fix weak authorization inside the application.", b.keys("legacy|application|custom|hybrid"), b.cite("NIST-800-207"), "medium"),
            rec("MOD-3", "Keep the old sign-in configured for 30 days after each move.", "A rollback that has not been kept ready does not work when needed.", b.keys("migration|strategy|legacy|moderniz"), b.cite("NORTHSTAR-REF"), "medium")],
        "decisions": [], "assumptions": ["The five applications are examples; a real inventory is needed"], "open_questions": ["Which applications have no vendor support?"],
        "risks": [risk("An unknown application still depends on LDAP", "high", "medium", "Log every directory query for 60 days before retirement")],
        "diagrams": [{"name": "waves", "title": "Migration waves", "mermaid": "flowchart LR\n" + "\n".join(f'  subgraph w{i}["Wave {i + 1}"]\n' + "\n".join(f'    a{i}{j}["{n}"]' for j, n in enumerate(g)) + "\n  end" for i, g in enumerate(groups)) + "\n  w0 --> w1 --> w2"}],
    }


# --- Review, engineering, advisory --------------------------------------------------


def security(b: Brief) -> Json:
    design = b.context["design"]
    threats = [("T-1", "A fake sign-in page captures credentials", "Spoofing", "Device to identity provider", "high", "high", "Origin-bound FIDO2 credentials with no phishable fallback"),
               ("T-2", "A stolen access token is replayed", "Spoofing", "Application to API", "medium", "high", "Five-minute tokens, audience check, proof of possession for high-risk APIs"),
               ("T-3", "Account recovery bypasses strong sign-in", "Elevation of privilege", "Help desk", "medium", "high", "Witnessed recovery, alerts and a waiting period"),
               ("T-4", "The policy decision point is unavailable", "Denial of service", "Application to API", "low", "high", "Local replicas; deny when no decision is available"),
               ("T-5", "An administrator hides their actions", "Repudiation", "Administration", "low", "high", "Append-only audit kept outside their control")]
    if "nonhuman" in design:
        threats += [("T-6", "A document tricks an AI agent into misusing its access", "Tampering", "Agent to tool", "high", "high", "Narrow tools, input marked as data, approval for high-impact actions"),
                    ("T-7", "One workload pretends to be another", "Spoofing", "Workload to workload", "low", "high", "Attestation by the platform, not by a stored secret")]
    if "modernization" in design:
        threats.append(("T-8", "Weak legacy sign-in is used to reach new systems", "Elevation of privilege", "Broker", "medium", "high", "Carry the original assurance level and require step-up"))
    if "governance" in design:
        threats.append(("T-9", "A former associate keeps access", "Elevation of privilege", "Provisioning", "medium", "high", "Leaver events within 15 minutes and daily reconciliation"))
    rule_findings = b.context.get("rule_findings", [])
    findings = [{"key": f"F-{i + 1}", "title": f["message"], "severity": "critical" if f["severity"] == "blocking" else "high", "blocking": f["severity"] == "blocking",
                 "detail": f"Design rule {f['rule']} failed.", "recommendation": "Correct the design and run the rules again.", "affected_agent": f["agent"], "source": f["rule"]} for i, f in enumerate(rule_findings)]
    n = len(findings)
    extra: list[tuple[str, str, str, str, str]] = []
    if "authentication" in design:
        extra.append(("Recovery depends on store managers following a process", "high", "Software cannot prove that a witness was present.", "Audit a sample of recoveries every month.", "authentication"))
    if "authorization" in design:
        extra.append(("Access depends on correct store and region data", "high", "A late transfer record leaves access to the old store.", "Reconcile attributes with HR every day and alert on differences.", "authorization"))
    if "pam_pki" in design:
        extra.append(("Approvers must be reachable for elevation", "medium", "Slow approval pushes people towards break-glass accounts.", "Name deputies and measure approval time.", "pam_pki"))
    if "governance" in design:
        extra.append(("Leaver events depend on timely HR data", "high", "Access stays open until HR records the end date.", "Give managers an urgent leaver route.", "governance"))
    if "nonhuman" in design:
        extra.append(("Prompt injection cannot be fully prevented", "high", "An agent can misuse access that it legitimately holds.", "Require a person for actions that spend money or change data.", "nonhuman"))
    if "modernization" in design:
        extra.append(("The application inventory is an example", "medium", "Unknown LDAP clients may exist.", "Log directory queries before planning retirement.", "modernization"))
    findings += [{"key": f"F-{n + i + 1}", "title": t, "severity": s, "blocking": False, "detail": d, "recommendation": r, "affected_agent": a, "source": "reviewer"} for i, (t, s, d, r, a) in enumerate(extra)]
    blocking = any(f["blocking"] for f in findings)
    return {
        "summary": "The design must change before it can proceed." if blocking else "No blocking problem found. The remaining findings need an owner before rollout.",
        "verdict": "redesign" if blocking else "pass with conditions",
        "threats": [dict(zip(("key", "title", "stride", "boundary", "likelihood", "impact", "mitigation"), t, strict=True)) for t in threats],
        "findings": findings,
        "controls": [
            {"control": "Phishing-resistant sign-in", "reference": "NIST SP 800-63B-4", "status": "designed"}, {"control": "Separate decision and enforcement", "reference": "NIST SP 800-207", "status": "designed"},
            {"control": "Authorization code with PKCE", "reference": "RFC 9700", "status": "designed"}, {"control": "Automated provisioning and removal", "reference": "SCIM 2.0, NIST CSF 2.0 PR.AA", "status": "designed" if "governance" in design else "gap"},
            {"control": "Limited agent permissions", "reference": "OWASP Agentic ASI03", "status": "designed" if "nonhuman" in design else "gap"},
            {"control": "Identity proofing", "reference": "NIST SP 800-63A-4", "status": "needs organisation"}, {"control": "Incident response", "reference": "NIST CSF 2.0 RS", "status": "needs organisation"}],
        "recommendations": [rec("SEC-1", "Test recovery and revocation before the first pilot.", "They are used rarely and matter most when something has gone wrong.", [r["key"] for r in b.requirements[:1]], b.cite("NIST-800-63B-4", "NIST-CSF-2"))],
        "risks": [risk(t[1], t[4], t[5], t[6]) for t in threats[:6]],
    }


APP = '''"""Reference resource server: validates the token, then asks OPA. Denies on any doubt."""

import os
from typing import Any

import httpx
import jwt
from fastapi import Depends, FastAPI, Header, HTTPException

app = FastAPI(title="Reference inventory API")


def signing_key(token: str) -> Any:
    return jwt.PyJWKClient(os.environ["OIDC_JWKS_URL"]).get_signing_key_from_jwt(token).key


def subject(authorization: str = Header(default="")) -> dict[str, Any]:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "missing token")
    try:
        return jwt.decode(token, signing_key(token), algorithms=["RS256", "ES256"], issuer=os.environ["OIDC_ISSUER"],
                          audience=os.environ["OIDC_AUDIENCE"], options={"require": ["exp", "iss", "aud", "sub"]})
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "invalid token") from exc


def ask_policy(document: dict[str, Any]) -> bool:
    try:
        reply = httpx.post(f"{os.environ['OPA_URL']}/v1/data/retail/authz/decision", json={"input": document}, timeout=2)
        reply.raise_for_status()
        return reply.json()["result"]["allow"] is True
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return False


@app.get("/stores/{store}/inventory")
def inventory(store: str, claims: dict[str, Any] = Depends(subject)) -> dict[str, Any]:
    document = {
        "subject": {"type": "user", "id": claims["sub"], "tenant": claims.get("tenant"), "roles": claims.get("roles", []),
                    "store": claims.get("store"), "region": claims.get("region")},
        "action": "inventory.read",
        "resource": {"type": "inventory", "tenant": claims.get("tenant"), "store": store, "region": claims.get("region")},
        "context": {},
    }
    if not ask_policy(document):
        raise HTTPException(403, "not permitted")
    return {"store": store, "items": []}
'''

APP_TEST = '''import time

import jwt
import main
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

KEY = ec.generate_private_key(ec.SECP256R1())
CLAIMS = {"iss": "https://idp.test", "aud": "inventory-api", "sub": "u1", "tenant": "northstar", "roles": ["store_associate"], "store": "0412"}


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setenv("OIDC_ISSUER", "https://idp.test")
    monkeypatch.setenv("OIDC_AUDIENCE", "inventory-api")
    monkeypatch.setenv("OPA_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(main, "signing_key", lambda token: KEY.public_key())


def call(allow=None, monkeypatch=None, key=KEY, **changes):
    if allow is not None:
        monkeypatch.setattr(main, "ask_policy", lambda document: allow)
    token = jwt.encode({**CLAIMS, "exp": time.time() + 60, **changes}, key, algorithm="ES256")
    return TestClient(main.app).get("/stores/0412/inventory", headers={"Authorization": f"Bearer {token}"}).status_code


def test_allowed(monkeypatch):
    assert call(True, monkeypatch) == 200


def test_policy_denies(monkeypatch):
    assert call(False, monkeypatch) == 403


def test_policy_unreachable_is_denied():
    assert call() == 403


def test_missing_token():
    assert TestClient(main.app).get("/stores/0412/inventory").status_code == 401


@pytest.mark.parametrize("bad", [{"aud": "other"}, {"iss": "https://evil.test"}, {"exp": 1}])
def test_bad_claims(monkeypatch, bad):
    assert call(True, monkeypatch, **bad) == 401


def test_wrong_signature(monkeypatch):
    assert call(True, monkeypatch, key=ec.generate_private_key(ec.SECP256R1())) == 401
'''

TERRAFORM = '''terraform {
  required_version = ">= 1.9"
  required_providers {
    keycloak = {
      source  = "keycloak/keycloak"
      version = "~> 5.0"
    }
  }
}

# Connection settings come from KEYCLOAK_* environment variables, never from this file.
provider "keycloak" {}

variable "realm_id" {
  type        = string
  description = "Existing realm that receives the client."
}

variable "redirect_uris" {
  type        = list(string)
  description = "Exact redirect addresses. Wildcards are rejected."
  validation {
    condition     = alltrue([for u in var.redirect_uris : !strcontains(u, "*")])
    error_message = "Redirect addresses must not contain wildcards."
  }
}

resource "keycloak_openid_client" "store_app" {
  realm_id                     = var.realm_id
  client_id                    = "store-app"
  name                         = "Store application"
  access_type                  = "CONFIDENTIAL"
  standard_flow_enabled        = true
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  service_accounts_enabled     = false
  pkce_code_challenge_method   = "S256"
  valid_redirect_uris          = var.redirect_uris
  access_token_lifespan        = "300"
}

resource "keycloak_openid_audience_protocol_mapper" "inventory" {
  realm_id                 = var.realm_id
  client_id                = keycloak_openid_client.store_app.id
  name                     = "inventory-api-audience"
  included_custom_audience = "inventory-api"
  add_to_access_token      = true
  add_to_id_token          = false
}
'''


def engineering(b: Brief) -> Json:
    rego = b.context.get("policy", {}).get("rego")
    files = [
        {"path": "app/main.py", "language": "python", "purpose": "Resource server that checks the token and asks OPA", "content": APP},
        {"path": "app/test_main.py", "language": "python", "purpose": "Tests, including the cases that must be refused", "content": APP_TEST},
        {"path": "terraform/main.tf", "language": "terraform", "purpose": "Keycloak client with only the safe flow enabled", "content": TERRAFORM},
        {"path": "keycloak/client.json", "language": "json", "purpose": "The same client for import without Terraform", "content": '{\n  "clientId": "store-app",\n  "publicClient": false,\n  "standardFlowEnabled": true,\n  "implicitFlowEnabled": false,\n  "directAccessGrantsEnabled": false,\n  "redirectUris": ["http://localhost:3001/callback"],\n  "attributes": {\n    "pkce.code.challenge.method": "S256",\n    "access.token.lifespan": "300"\n  }\n}\n'},
        {"path": "README.md", "language": "markdown", "purpose": "How to run it", "content": "# Reference implementation\n\nSet `OIDC_ISSUER`, `OIDC_AUDIENCE`, `OIDC_JWKS_URL` and `OPA_URL`, then run `uvicorn main:app` in `app/`.\nReview the code before using it anywhere outside the lab.\n"}]
    if rego:
        files.insert(0, {"path": "policy/authz.rego", "language": "rego", "purpose": "The approved policy, unchanged", "content": rego})
    return {
        "summary": f"{len(files)} files: a resource server with refusal tests, the client configuration" + (" and the approved policy." if rego else "."),
        "files": files, "run_notes": ["Tests run in a container without network access", "Terraform is validated only; nothing is applied"],
        "recommendations": [rec("ENG-1", "Start new services from the reference resource server.", "It already refuses wrong issuers, audiences, signatures and expired tokens.", [r["key"] for r in b.requirements if re.search("api|application|implementation", r["text"], re.I)], b.cite("RFC-9700", "OPA"))],
    }


def advisory(b: Brief) -> Json:
    design = b.context["design"]
    adr = [("Use FIDO2 credentials that travel with the associate", "Shared tills cannot hold personal passkeys.", "Issue FIDO2 badges with a PIN.", ["Passkeys on personal phones", "One-time codes"], "Badge logistics become a support process.", "authentication"),
           ("Decide access centrally with OPA", "Each application makes its own access decisions today.", "Use one policy engine with enforcement in each service.", ["Rules inside each application", "Identity provider roles only"], "OPA must run close to services and be highly available.", "authorization"),
           ("Give every AI agent an attested identity", "Agents often share a service account.", "Issue SPIFFE identities and keep an owner registry.", ["Shared service accounts", "Long-lived API keys"], "Agents must run where they can be attested.", "nonhuman"),
           ("Remove standing administrator access", "Permanent privilege is the most valuable target.", "Use approved elevation of 60 minutes or less.", ["Permanent accounts with monitoring"], "Approvers must be reachable at all hours.", "pam_pki"),
           ("Retire LDAP last", "Several systems still bind to the directory.", "Migrate in dependency order with side-by-side sign-in.", ["Single cut-over"], "Two sign-in systems run for a time.", "modernization"),
           ("Drive access from HR events", "Tickets leave access behind.", "Provision and remove access by SCIM.", ["Manual tickets", "Nightly batch"], "HR data quality becomes a security concern.", "governance")]
    records = [{"number": i + 1, "title": t, "context": c, "decision": d, "alternatives": alt, "consequences": q} for i, (t, c, d, alt, q, _) in enumerate(a for a in adr if a[5] in design)]
    for item in b.context.get("resolved_decisions", []):
        records.append({"number": len(records) + 1, "title": f"Set {item['key'].replace('_', ' ')} to {item['value']}", "context": "Specialists proposed different values.", "decision": item["reason"], "alternatives": [], "consequences": "Applications must refresh tokens more often."})
    scores = [("Managed identity service", "Operating effort", 5, "The vendor runs it"), ("Managed identity service", "Control and portability", 2, "Depends on the vendor's roadmap"), ("Managed identity service", "Workload identity support", 3, "Varies; verify for each vendor"),
              ("Self-hosted open source", "Operating effort", 2, "Needs a skilled team at all hours"), ("Self-hosted open source", "Control and portability", 5, "Standard protocols and full configuration"), ("Self-hosted open source", "Workload identity support", 4, "Works with SPIFFE; some features are in preview")]
    return {
        "summary": "Decision records, neutral option scores and measures of success. The scores are illustrative and need real evaluation.",
        "decision_records": records, "options": [dict(zip(("option", "criterion", "score", "note"), s, strict=True)) for s in scores],
        "kpis": [{"name": "Phishing-resistant sign-ins", "baseline": "Unknown; measure first", "target": "95% of workforce", "data_source": "Identity provider events"},
                 {"name": "Time to remove a leaver's access", "baseline": "Unknown; measure first", "target": "15 minutes for 99%", "data_source": "Provisioning log"},
                 {"name": "Decisions made by central policy", "baseline": "Assumed near zero", "target": "80% of priority APIs", "data_source": "OPA decision logs"},
                 {"name": "Standing privileged accounts", "baseline": "Unknown; measure first", "target": "Break-glass only", "data_source": "Privileged access system"},
                 {"name": "Agents with an owner and expiry", "baseline": "Unknown; measure first", "target": "100%", "data_source": "Agent registry"}],
        "engineering_standards": ["Validate issuer, audience, expiry and signature on every call", "Deny when the policy decision is unavailable", "Never store a long-lived credential when a workload identity is possible", "Every policy change ships with tests that must be refused"],
        "recommendations": [rec("ADV-1", "Measure current values before setting contractual targets.", "Most baselines are unknown, so improvement cannot yet be claimed.", [r["key"] for r in b.requirements[:1]], b.cite("NIST-CSF-2"))],
    }


BUILDERS: dict[str, Callable[[Brief], Json]] = {
    "Classification": classification, "SupervisorPlan": plan, "Reconciliation": reconciliation,
    "IAMArchitectureDesign": architecture, "AuthenticationArchitecture": authentication, "AuthorizationArchitecture": authorization,
    "IdentityGovernanceDesign": governance, "NonHumanIdentityDesign": nonhuman, "PrivilegedAccessAndPKIDesign": pam_pki,
    "IAMModernizationPlan": modernization, "IAMSecurityAssessment": security, "IAMImplementationPackage": engineering,
    "ArchitectureGovernancePackage": advisory,
}
