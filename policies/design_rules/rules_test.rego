package design_rules_test

import data.design_rules

method := {
	"population": "Store associates", "assurance": "AAL2", "credential": "security_key", "fallbacks": [],
	"shared_device": true, "session_max_minutes": 480, "recovery": "manager witnessed",
}

rules_for(design) := {f.rule | some f in found} if {
	found := design_rules.findings with input as design
}

auth(change) := {"authentication": {"methods": [object.union(method, change)], "oauth_flows": ["authorization_code_pkce"]}}

test_good_design_has_no_findings if rules_for(auth({})) == set()

test_synced_passkey_at_aal3 if "DR01" in rules_for(auth({"assurance": "AAL3", "credential": "synced_passkey"}))

test_sms_fallback if "DR02" in rules_for(auth({"fallbacks": ["sms_otp"]}))

test_personal_passkey_on_shared_device if "DR03" in rules_for(auth({"credential": "platform_passkey"}))

test_long_session if "DR04" in rules_for(auth({"session_max_minutes": 2000}))

test_implicit_flow if "DR05" in rules_for({"authentication": {"methods": [], "oauth_flows": ["implicit"]}})

test_missing_recovery if "DR06" in rules_for(auth({"recovery": ""}))

test_bad_agent if {
	rules_for({"nonhuman": {"agent_classes": [{
		"name": "bot", "owner_role": "", "shared_identity": true, "credential_ttl_minutes": 600,
	}]}}) == {"DR07", "DR08", "DR09"}
}

test_governance if {
	rules_for({"governance": {"leaver_sla_minutes": 1440, "sod_rules": [{"name": "x", "conflicting": ["a"]}]}}) == {"DR10", "DR11"}
}

test_pam if {
	rules_for({"pam_pki": {
		"standing_privilege": true, "break_glass": {"alerting": false},
		"certificates": [{"name": "svc", "kind": "workload", "ttl_hours": 720}],
	}}) == {"DR12", "DR13", "DR14"}
}
