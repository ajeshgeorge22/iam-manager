---
id: NORTHSTAR-REF
title: Northstar reference architecture (synthetic)
version: 1
organization: northstar
synthetic: true
---
## Environment
Northstar is an invented retailer with 50,000 workforce identities, 2,000 stores, 10,000 suppliers and partners and 500 applications. Some applications use LDAP, SAML or their own sessions.
## Target state
Workforce, customer, supplier and workload identities stay in separate domains. Every access decision goes to a central policy decision point with enforcement next to each resource.
## Migration order
Applications with simple federation move first. Systems that bind to LDAP move next. The directory is retired last, and the old sign-in stays available for 30 days after each move.
## Joiner, mover and leaver rules
HR is the source for associates. Movers lose old access before they gain new access. A leaver loses all access within 15 minutes, and agents they own are reassigned or suspended.
## Separation of duties
The person who creates an order cannot approve it. A person cannot hold the store manager and finance approver roles together when creating or approving orders.
## Privileged access and break-glass
Administrators have no standing access. Elevation lasts at most 60 minutes. Two break-glass accounts are kept in separate safes, and each use is reviewed within 24 hours.
## AI agents
Every agent has a named owner, a narrow scope, an expiry date and its own identity. The registry is checked on each decision, so revocation applies to the next request.
