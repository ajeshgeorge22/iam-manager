package platform.authz_test

import data.platform.authz

org := "org-1"

user(id, roles) := {"kind": "user", "id": id, "roles": roles, "organization_id": org}

ask(subject, action, resource) := result if {
	result := authz.decision.allow with input as {
		"subject": subject, "action": action,
		"resource": object.union({"organization_id": org}, resource),
	}
}

art := {"requester_id": "alice", "editor_ids": ["alice"], "approver_id": "rita"}

test_architect_creates if ask(user("alice", ["architect"]), "request.create", {})

test_empty_input_denied if not authz.decision.allow with input as {}

test_unknown_role_denied if not ask(user("eve", ["janitor"]), "request.read", {})

test_other_org_denied if not ask(user("alice", ["architect"]), "request.read", {"organization_id": "org-2"})

test_reviewer_approves if ask(user("rita", ["security_reviewer"]), "artifact.approve", art)

test_architect_cannot_approve if not ask(user("bob", ["architect"]), "artifact.approve", art)

test_requester_with_reviewer_role_cannot_approve if {
	not ask(user("alice", ["architect", "security_reviewer"]), "artifact.approve", art)
}

test_editor_cannot_approve if {
	not ask(user("ed", ["security_reviewer"]), "artifact.approve", object.union(art, {"editor_ids": ["ed"]}))
}

test_unknown_requester_cannot_be_approved if {
	not ask(user("rita", ["security_reviewer"]), "artifact.approve", {"editor_ids": []})
}

test_release_manager_promotes if ask(user("remy", ["release_manager"]), "artifact.promote", art)

test_approver_cannot_promote if {
	not ask(user("rita", ["security_reviewer", "release_manager"]), "artifact.promote", art)
}

test_unapproved_cannot_be_promoted if not ask(user("remy", ["release_manager"]), "artifact.promote", {"requester_id": "alice"})

test_only_owner_revises if not ask(user("bob", ["architect"]), "request.revise", {"requester_id": "alice"})

test_proposer_cannot_approve_agent if {
	not ask(user("rita", ["security_reviewer"]), "registry.approve", {"proposer_id": "rita"})
}

agent(name) := {"kind": "agent", "agent": name, "organization_id": org}

test_agent_uses_own_tool if ask(agent("engineering"), "tool.call", {"tool": "sandbox.run_template"})

test_agent_cannot_use_other_tool if not ask(agent("modernization"), "tool.call", {"tool": "sandbox.run_template"})

test_agent_cannot_approve if not ask(agent("supervisor"), "artifact.approve", art)

test_unknown_agent_denied if not ask(agent("ghost"), "tool.call", {"tool": "knowledge.search"})
