# Limits what callers on the network may ask of OPA itself. Without this rule, any
# service that can reach OPA could replace its policies.
package system.authz

default allow := false

allow if {
	input.method == "POST"
	input.path[0] == "v1"
	input.path[1] == "data"
	input.path[2] in {"platform", "retail", "design_rules"}
}

allow if {
	input.method == "GET"
	input.path[0] in {"health", "metrics"}
}
