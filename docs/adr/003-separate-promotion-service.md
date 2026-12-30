# ADR 003: Only a separate service can publish a policy

**Status:** accepted, December 2026

**Context.** The API faces the network and the worker handles untrusted text. Either could be compromised.

**Decision.** A small service holds the only signing key and its own database login. It accepts only the number of a version, and reads everything else again: both approvals, hashes, expiry and tests. OPA accepts only signed bundles.

**Consequences.** Taking over the API or the worker is not enough to change the live policy. There is one more service to run, and its key needs protection. In production the key belongs in an HSM or a key service.
