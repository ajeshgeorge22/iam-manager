---
id: SPIFFE
title: SPIFFE and SPIRE workload identity (summary)
version: 1.16 summary 1
url: https://spiffe.io/docs/latest/
---
## Workload identity
A SPIFFE ID is a URI that names a workload inside a trust domain. An SVID is the document that proves it, as an X.509 certificate or a JWT.
## Attestation
SPIRE first verifies the node and then the process that asks for an identity, using facts reported by the platform. The workload does not need a stored secret to get its first credential.
## Short lifetimes and rotation
SVIDs are short-lived and the agent renews them before they expire. Short lifetimes reduce the need for revocation lists.
## JWT-SVID limits
A JWT-SVID can be replayed by whoever holds it until it expires. Use X.509 SVIDs with mutual TLS where possible, one audience per JWT, and lifetimes of minutes.
