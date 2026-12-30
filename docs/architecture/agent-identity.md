# Workload and AI-agent identity

<!-- diagram: 08-agent-identity-lifecycle -->
```mermaid
stateDiagram-v2
  [*] --> Requested: owner submits purpose, tools, resources, expiry
  Requested --> Rejected: reviewer declines
  Requested --> Registered: a different person approves
  Registered --> Active: SPIRE entry created, workload attested
  Active --> Active: SVID rotates automatically
  Active --> ScopeReview: wider permissions requested
  ScopeReview --> Active: approved or declined
  Active --> Suspended: kill switch, anomaly, or owner leaves
  Suspended --> Active: re-approved
  Suspended --> Revoked
  Active --> Expired: registration end date reached
  Expired --> Registered: renewed with approval
  Expired --> Revoked: not renewed
  Rejected --> [*]
  Revoked --> [*]: entry deleted, denied by OPA, audit kept
```
<!-- /diagram -->

The lab's `replenishment-agent` demonstrates the full path:

1. SPIRE attests its container and issues a SPIFFE ID such as `spiffe://northstar.example/agent/replenishment`.
2. It exchanges its JWT-SVID for a short-lived Keycloak token whose audience is `inventory-api`.
3. The token names the agent itself. The registry names its accountable owner. A token that names a person and the agent together (`act`) was planned but not built.
4. The inventory API validates the token, and OPA checks the registry entry, delegated scope and revocation status.
5. Revoking it in the registry denies its next request. Token expiry is the backstop, not the main control.

The path uses only supported Keycloak features: signed JWT client authentication, with SPIRE as the issuer.
