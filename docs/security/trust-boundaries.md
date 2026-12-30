# Zones and trust boundaries

The platform designs security controls, so it has to demonstrate them. Zero Trust is applied to the platform itself as well as to its output.

| # | Boundary | What crosses | Controls |
|---|---|---|---|
| B1 | Browser to web app | User input, uploads | HttpOnly SameSite cookie, CSRF token, content security policy, size and type limits |
| B2 | Web app to API | Bearer token | Issuer, audience, expiry and signature checks; OPA decision per request |
| B3 | Application to data | Queries | Separate database roles, row-level security, parameterized queries |
| B4 | Worker to LLM provider | Prompts and responses | Redaction, budget, structured output; response treated as untrusted |
| B5 | Agent to tool | Tool arguments and results | Tool gateway |
| B6 | Gateway to sandbox | Generated code | Fixed templates, no network, throwaway container |
| B7 | Platform to live policy | Approved bundle | Promotion service, hash check, signature |
| B8 | Between tenants | Nothing should | OPA and row-level security |

The most important boundary is B4 and B5 together. **Anything an LLM returns is treated like input from an anonymous user**, even when the platform wrote the prompt.
