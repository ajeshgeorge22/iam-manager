# ADR 005: Autonomous agents get attested identities, not secrets

**Status:** accepted, December 2026

**Context.** AI agents often use a stored key that belongs to a person or a team. It is hard to trace, hard to limit and rarely changed.

**Decision.** SPIRE checks the container and issues a short-lived identity. Keycloak and Vault accept it in place of a secret. A registry records owner, purpose, scope and end date, and the resource server reads it on every request.

**Consequences.** Nothing in the agent can be stolen and used for long, and revoking works on the next call. The registry becomes critical: when it cannot be read, agents are refused. Whoever controls the container platform can still obtain any identity.
