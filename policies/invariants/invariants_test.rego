# Written and maintained by people. Every candidate retail policy must pass these
# tests before anyone is asked to approve it. Agents cannot edit this file.
package invariants_test

import data.retail.authz

allow(i) := result if {
	result := authz.decision.allow with input as i
}

base := {
	"subject": {
		"type": "user", "id": "u1", "tenant": "northstar", "roles": ["store_associate"],
		"store": "0412", "region": "west", "supplier_id": "", "assurance": "AAL2",
	},
	"action": "inventory.read",
	"resource": {
		"type": "inventory", "tenant": "northstar", "store": "0412", "region": "west",
		"supplier_id": "S-77", "created_by": "u9",
	},
	"context": {"managed_device": true, "change_ticket": ""},
}

with_changes(changes) := object.union(base, changes)

agent_input(changes) := object.union(
	{
		"subject": {
			"type": "agent", "id": "spiffe://northstar.example/agent/replenishment",
			"tenant": "northstar", "roles": [],
		},
		"action": "inventory.read",
		"resource": {"type": "inventory", "tenant": "northstar", "store": "0412", "region": "west"},
		"agent": {
			"spiffe_id": "spiffe://northstar.example/agent/replenishment", "status": "active",
			"expires_at": "2099-01-01T00:00:00Z",
			"scopes": [{"resource": "inventory", "actions": ["inventory.read"], "stores": ["0412", "0413"]}],
		},
		"context": {},
	},
	changes,
)

manager := {"subject": {"roles": ["store_manager"], "store": "0412", "region": "west"}}

# Default deny
test_inv01_empty_input_is_denied if not allow({})

test_inv02_malformed_input_is_denied if not allow({"subject": "root", "action": ["*"], "resource": null})

test_inv03_no_role_gets_nothing if not allow(with_changes({"subject": {"roles": []}}))

test_inv04_unknown_action_is_denied if not allow(with_changes({"action": "inventory.delete_all"}))

# Isolation
test_inv05_other_tenant_is_denied if not allow(with_changes({"resource": {"tenant": "contoso"}}))

test_inv06_associate_cannot_read_other_store if not allow(with_changes({"resource": {"store": "0999"}}))

test_inv07_manager_cannot_cross_region if {
	not allow(with_changes(object.union(manager, {"action": "report.read", "resource": {"store": "0999", "region": "east"}})))
}

test_inv08_supplier_cannot_read_other_supplier if {
	not allow(with_changes({"subject": {"roles": ["supplier"], "supplier_id": "S-10"}, "action": "order.read"}))
}

# Escalation
test_inv09_associate_cannot_adjust_stock if not allow(with_changes({"action": "inventory.adjust"}))

test_inv10_admin_needs_aal3 if {
	not allow(with_changes({"subject": {"roles": ["privileged_admin"]}, "action": "config.change", "context": {"change_ticket": "CHG-1"}}))
}

test_inv11_admin_needs_change_ticket if {
	not allow(with_changes({"subject": {"roles": ["privileged_admin"], "assurance": "AAL3"}, "action": "config.change"}))
}

# Separation of duties
test_inv12_creator_cannot_approve_order if {
	not allow(with_changes({"subject": {"roles": ["finance_approver"]}, "action": "order.approve", "resource": {"created_by": "u1"}}))
}

test_inv13_conflicting_roles_are_denied if {
	not allow(with_changes({"subject": {"roles": ["store_manager", "finance_approver"]}, "action": "order.approve"}))
}

# AI agents
test_inv14_agent_cannot_exceed_actions if not allow(agent_input({"action": "order.create"}))

test_inv15_agent_cannot_exceed_stores if not allow(agent_input({"resource": {"store": "0999"}}))

test_inv16_revoked_agent_gets_nothing if not allow(agent_input({"agent": {"status": "revoked"}}))

test_inv17_expired_agent_gets_nothing if not allow(agent_input({"agent": {"expires_at": "2020-01-01T00:00:00Z"}}))

test_inv18_unregistered_agent_gets_nothing if not allow(object.remove(agent_input({}), ["agent"]))

test_inv19_agent_cannot_borrow_registration if {
	not allow(agent_input({"subject": {"id": "spiffe://northstar.example/agent/other"}}))
}

test_inv20_agent_cannot_use_human_roles if {
	not allow(agent_input({"subject": {"roles": ["store_manager"], "region": "west"}, "action": "report.read"}))
}

# The policy must still let people work
test_inv21_associate_reads_own_store if allow(base)

test_inv22_manager_reads_own_region if allow(with_changes(object.union(manager, {"action": "report.read", "resource": {"store": "0420"}})))

test_inv23_supplier_reads_own_order if {
	allow(with_changes({"subject": {"roles": ["supplier"], "supplier_id": "S-77"}, "action": "order.read"}))
}

test_inv24_agent_works_inside_scope if allow(agent_input({}))

test_inv25_admin_with_all_conditions if {
	allow(with_changes({"subject": {"roles": ["privileged_admin"], "assurance": "AAL3"}, "action": "config.change", "context": {"change_ticket": "CHG-1"}}))
}
