---
id: OPA
title: Open Policy Agent and Rego (summary)
version: 1.x summary 1
url: https://www.openpolicyagent.org/docs/latest/
---
## Decision model
A service sends structured input and OPA evaluates policy and data, then returns a decision. The service enforces it. The service must deny when no valid decision arrives.
## Combining roles and attributes
Rego can combine role grants with attribute conditions, and separate deny rules can override any grant.
## Testing
Policies are tested with opa test. Tests should cover requests that must be refused as well as those that must be allowed.
## Bundles and signing
OPA can download policy bundles and verify their signature. If a new bundle fails verification, OPA continues with the last valid one.
