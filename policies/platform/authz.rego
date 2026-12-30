# Who may do what inside IAM Architect AI. The API and the tool gateway ask this
# policy before every action. Anything not listed is denied.
package platform.authz

default decision := {"allow": false, "reasons": ["not permitted for this role"]}

decision := {"allow": true, "reasons": []} if {
	allowed
	count(denials) == 0
}

decision := {"allow": false, "reasons": sort(denials)} if count(denials) > 0

# --- Role permissions -------------------------------------------------------

permissions := {
	"architect": {
		"request.create", "request.read", "request.revise", "request.clarify", "request.cancel",
		"artifact.read", "policy.read", "policy.validate", "policy.simulate",
		"registry.read", "registry.propose", "dashboard.read", "lab.read",
	},
	"security_reviewer": {
		"request.read", "artifact.read", "artifact.approve", "artifact.reject", "policy.read",
		"policy.validate", "policy.simulate", "registry.read", "registry.approve", "registry.revoke",
		"audit.read", "dashboard.read", "lab.read",
	},
	"release_manager": {
		"request.read", "artifact.read", "artifact.promote", "policy.read", "policy.simulate",
		"registry.read", "audit.read", "dashboard.read", "lab.read",
	},
	"platform_admin": {"registry.read", "registry.revoke", "audit.read", "dashboard.read", "lab.read"},
	"auditor": {"request.read", "artifact.read", "policy.read", "registry.read", "audit.read", "dashboard.read", "lab.read"},
}

# Actions an architect may take only on a request they submitted.
own_request_only := {"request.revise", "request.clarify", "request.cancel"}

allowed if {
	input.subject.kind == "user"
	some role in input.subject.roles
	input.action in permissions[role]
}

allowed if {
	input.subject.kind == "agent"
	input.action == "tool.call"
	input.resource.tool in agent_tools[input.subject.agent]
}

# --- Agent tool allowlist ---------------------------------------------------
# There is no tool to approve, promote, deploy, read secrets or run a command.

common_tools := {"knowledge.search", "request.read"}

agent_tools := {
	"supervisor": common_tools,
	"architecture": common_tools | {"diagram.validate"},
	"authentication": common_tools | {"design_rules.check"},
	"authorization": common_tools | {"policy.test_candidate"},
	"governance": common_tools | {"design_rules.check"},
	"nonhuman": common_tools | {"design_rules.check"},
	"pam_pki": common_tools | {"design_rules.check"},
	"modernization": common_tools | {"dependency.order_waves"},
	"security": common_tools | {"design_rules.check"},
	"engineering": common_tools | {"sandbox.run_template"},
	"advisory": common_tools | {"diagram.validate"},
}

# --- Explicit denials (always win) ------------------------------------------

denials contains "different organisation" if {
	input.resource.organization_id != input.subject.organization_id
}

denials contains "organisation missing" if not input.resource.organization_id

denials contains "organisation missing" if not input.subject.organization_id

denials contains "only the person who submitted this request may do that" if {
	input.subject.kind == "user"
	input.action in own_request_only
	input.resource.requester_id != input.subject.id
}

deciding := {"artifact.approve", "artifact.reject"}

denials contains "you submitted this request, so someone else must decide" if {
	input.action in deciding
	input.resource.requester_id == input.subject.id
}

denials contains "you edited this version, so someone else must decide" if {
	input.action in deciding
	input.subject.id in input.resource.editor_ids
}

denials contains "submitter of this item could not be confirmed" if {
	input.action in deciding
	not input.resource.requester_id
}

denials contains "the approver cannot also promote" if {
	input.action == "artifact.promote"
	input.resource.approver_id == input.subject.id
}

denials contains "no approver recorded" if {
	input.action == "artifact.promote"
	not input.resource.approver_id
}

denials contains "you proposed this agent, so someone else must approve it" if {
	input.action == "registry.approve"
	input.resource.proposer_id == input.subject.id
}

denials contains "agents may only call tools" if {
	input.subject.kind == "agent"
	input.action != "tool.call"
}
