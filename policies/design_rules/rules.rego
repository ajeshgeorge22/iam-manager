# Checks on the structured design itself. Same design in, same findings out.
package design_rules

findings contains {"rule": rule, "severity": severity, "message": message, "agent": agent} if {
	some f in raw
	[rule, severity, agent, message] := f
}

checked := {
	"DR01", "DR02", "DR03", "DR04", "DR05", "DR06", "DR07", "DR08",
	"DR09", "DR10", "DR11", "DR12", "DR13", "DR14",
}

# --- Authentication ---------------------------------------------------------

phishable := {"sms_otp", "voice_otp", "totp", "push", "email_link", "password", "security_questions"}

raw contains ["DR01", "blocking", "authentication", msg] if {
	some m in input.authentication.methods
	m.assurance == "AAL3"
	m.credential == "synced_passkey"
	msg := sprintf("%s: synced passkeys cannot be used at AAL3", [m.population])
}

raw contains ["DR02", "blocking", "authentication", msg] if {
	some m in input.authentication.methods
	some f in m.fallbacks
	f in phishable
	msg := sprintf("%s: %s is a phishable fallback", [m.population, f])
}

raw contains ["DR03", "blocking", "authentication", msg] if {
	some m in input.authentication.methods
	m.shared_device
	m.credential in {"platform_passkey", "synced_passkey"}
	msg := sprintf("%s: a shared device must not hold a personal passkey", [m.population])
}

raw contains ["DR04", "high", "authentication", msg] if {
	some m in input.authentication.methods
	limit := {"AAL2": 1440, "AAL3": 720}[m.assurance]
	m.session_max_minutes > limit
	msg := sprintf("%s: session of %d minutes is longer than %s allows", [m.population, m.session_max_minutes, m.assurance])
}

raw contains ["DR05", "blocking", "authentication", msg] if {
	some flow in input.authentication.oauth_flows
	flow in {"implicit", "password"}
	msg := sprintf("OAuth %s flow must not be used", [flow])
}

raw contains ["DR06", "high", "authentication", "every population needs an account recovery path"] if {
	some m in input.authentication.methods
	m.recovery == ""
}

# --- Non-human identity -----------------------------------------------------

raw contains ["DR07", "blocking", "nonhuman", msg] if {
	some a in input.nonhuman.agent_classes
	a.owner_role == ""
	msg := sprintf("%s has no accountable owner", [a.name])
}

raw contains ["DR08", "blocking", "nonhuman", msg] if {
	some a in input.nonhuman.agent_classes
	a.shared_identity
	msg := sprintf("%s shares an identity between agents", [a.name])
}

raw contains ["DR09", "high", "nonhuman", msg] if {
	some a in input.nonhuman.agent_classes
	a.credential_ttl_minutes > 60
	msg := sprintf("%s credentials live longer than 60 minutes", [a.name])
}

# --- Governance and privileged access ---------------------------------------

raw contains ["DR10", "high", "governance", "leaver access must be removed within 60 minutes"] if {
	input.governance.leaver_sla_minutes > 60
}

raw contains ["DR11", "blocking", "governance", msg] if {
	some r in input.governance.sod_rules
	count(r.conflicting) < 2
	msg := sprintf("SoD rule %s names fewer than two conflicting duties", [r.name])
}

raw contains ["DR12", "high", "pam_pki", "standing privileged access is not allowed"] if {
	input.pam_pki.standing_privilege
}

raw contains ["DR13", "blocking", "pam_pki", "break-glass use must raise an alert"] if {
	not input.pam_pki.break_glass.alerting
	input.pam_pki.break_glass
}

raw contains ["DR14", "high", "pam_pki", msg] if {
	some c in input.pam_pki.certificates
	c.kind == "workload"
	c.ttl_hours > 24
	msg := sprintf("%s certificates live longer than 24 hours", [c.name])
}
