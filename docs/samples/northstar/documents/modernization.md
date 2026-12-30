# Modernization

5 representative applications move in 3 waves ordered by dependency. Old and new sign-in run side by side, and the LDAP directory is retired last.

## Recommendations

### MOD-1 Move applications in dependency order and retire the directory last.

Switching off LDAP earlier would break systems that still bind to it.

Answers: BR-05, TR-03. Evidence: NORTHSTAR-REF.

### MOD-2 Use an identity-aware proxy where an application cannot be changed.

It adds modern sign-in without touching old code. It does not fix weak authorization inside the application.

Answers: BR-02, BR-06, TR-01, TR-03. Evidence: NIST-800-207.

### MOD-3 Keep the old sign-in configured for 30 days after each move.

A rollback that has not been kept ready does not work when needed.

Answers: BR-05, TR-03. Evidence: NORTHSTAR-REF.

## Migration waves

```mermaid
flowchart LR
  subgraph w0["Wave 1"]
    a00["Finance reporting"]
    a01["Store scheduling"]
    a02["Supplier portal"]
  end
  subgraph w1["Wave 2"]
    a10["Warehouse management"]
  end
  subgraph w2["Wave 3"]
    a20["Corporate LDAP directory"]
  end
  w0 --> w1 --> w2
```

## Risks

| title | impact | likelihood | mitigation |
|---|---|---|---|
| An unknown application still depends on LDAP | medium | high | Log every directory query for 60 days before retirement |

## Waves

| name | weeks | number | rollback | applications | exit criteria |
|---|---|---|---|---|---|
| Simple federation changes | 8 | 1 | Switch the application back to its previous provider; both stay configured for 30 days | Finance reporting; Store scheduling; Supplier portal | Sign-in success at or above the previous level for two weeks; No open high-risk findings |
| Proxy and session replacement | 12 | 2 | Switch the application back to its previous provider; both stay configured for 30 days | Warehouse management | Sign-in success at or above the previous level for two weeks; No open high-risk findings |
| Directory retirement | 16 | 3 | Restore the read-only directory replica, kept for 90 days | Corporate LDAP directory | Sign-in success at or above the previous level for two weeks; No open high-risk findings; No LDAP queries for 30 days |

## Assumptions

- The five applications are examples; a real inventory is needed

## Coexistence

- One session across old and new applications through the broker
- One-way directory synchronisation from the new source
- An identity-aware proxy for applications that cannot change

## Applications

| name | pattern | protocol | complexity | depends on | criticality |
|---|---|---|---|---|---|
| Corporate LDAP directory | Synchronise, then retire last | LDAP | high | Warehouse management; Store scheduling | high |
| Supplier portal | Move behind the federation broker, then OIDC | SAML 2.0 | medium |  | high |
| Warehouse management | Identity-aware proxy, then OIDC at the next upgrade | LDAP bind | high | Store scheduling | high |
| Store scheduling | Replace the session layer with OIDC | Custom sessions | medium |  | medium |
| Finance reporting | Change configuration to the new provider | SAML 2.0 | low |  | medium |

## Open questions

- Which applications have no vendor support?

## Decommissioning

- Watch for remaining queries
- Block new connections
- Archive the evidence
- Remove servers and service accounts
