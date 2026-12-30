# Northstar Retail Group sample policy. Human-written baseline that is live until
# an approved version replaces it. Synthetic data only.
package retail.authz

policy_id := "northstar-baseline"

default decision := {"allow": false, "reasons": ["no rule allows this"]}

decision := {"allow": true, "reasons": []} if {
	granted
	count(denied) == 0
}

decision := {"allow": false, "reasons": sort(denied)} if count(denied) > 0

# --- What each role may do --------------------------------------------------

granted if {
	"store_associate" in input.subject.roles
	input.subject.type == "user"
	input.action == "inventory.read"
	input.resource.store == input.subject.store
}

granted if {
	"store_manager" in input.subject.roles
	input.subject.type == "user"
	input.action in {"inventory.read", "inventory.adjust", "report.read", "order.create"}
	input.resource.region == input.subject.region
}

granted if {
	"finance_approver" in input.subject.roles
	input.subject.type == "user"
	input.action == "order.approve"
	input.resource.region == input.subject.region
}

granted if {
	"supplier" in input.subject.roles
	input.subject.type == "user"
	input.action == "order.read"
	input.resource.supplier_id == input.subject.supplier_id
}

granted if {
	"privileged_admin" in input.subject.roles
	input.subject.type == "user"
	input.action == "config.change"
	input.subject.assurance == "AAL3"
	input.context.managed_device
	input.context.change_ticket != ""
}

granted if {
	input.subject.type == "agent"
	some scope in input.agent.scopes
	input.action in scope.actions
	input.resource.type == scope.resource
	input.resource.store in scope.stores
}

# --- Denials that always win ------------------------------------------------

denied contains "different tenant" if input.subject.tenant != input.resource.tenant

denied contains "tenant missing" if not input.subject.tenant

denied contains "tenant missing" if not input.resource.tenant

denied contains "separation of duties: you created this order" if {
	input.action == "order.approve"
	input.resource.created_by == input.subject.id
}

denied contains "separation of duties: conflicting roles" if {
	input.action in {"order.create", "order.approve"}
	{"store_manager", "finance_approver"} & {r | some r in input.subject.roles} == {"store_manager", "finance_approver"}
}

denied contains "agent is not active" if {
	input.subject.type == "agent"
	object.get(input, ["agent", "status"], "unknown") != "active"
}

denied contains "agent registration expired" if {
	input.subject.type == "agent"
	time.parse_rfc3339_ns(input.agent.expires_at) < time.now_ns()
}

denied contains "agent identity does not match its registration" if {
	input.subject.type == "agent"
	object.get(input, ["agent", "spiffe_id"], "none") != input.subject.id
}
