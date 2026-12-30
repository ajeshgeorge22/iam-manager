# Limitations

What this project does not do, or does only in a simplified way. Read this before showing or reusing it.

## Artificial intelligence

- **No live language model has been used.** The agents run with a scripted model: prepared text chosen by keywords in the request. Everything around it is real: the workflow, schema checks, policy engine, sandbox, approvals and audit. The application shows a banner while this mode is on.
- The adapter for Claude exists and its response handling is written, but it has not been tested against the live service. The planned second adapter for OpenAI was not built.
- The evaluation cases show that routing, structure and controls work. They say **nothing about the quality of a language model's advice**. The keyword rules were adjusted while these same cases were being run, so 8 of 8 is not an independent result.
- Token and cost figures from scripted runs are estimates or zero, not a bill.
- Text that tries to change the agents' behaviour had no effect in a test. With a scripted model this proves the missing tools and the approvals, not the resistance of a live model.

## Identity lab

- Vault runs in development mode: unsealed, in memory and without TLS.
- Traffic inside the local network is not encrypted, and Keycloak runs in development mode over HTTP. This is acceptable on one machine only.
- SPIRE recognises containers by their Docker labels. Whoever controls Docker can therefore obtain any identity.
- The ten design agents share the worker's identity. Only the lab's autonomous agent has its own.
- "On behalf of a person" is not shown with token exchange. The agent acts under its own identity, and the registry names its owner.
- The passkey demonstration uses Chrome's virtual security key, not a physical one.
- A SAML login at the supplier portal is tied to a request the portal made, but not to the same browser.
- When an agent's owner leaves, the agent is not suspended automatically.
- After someone leaves, new sign-ins fail at once. An access token that already exists stays valid for up to five minutes in services that do not check the account.

## Platform

- The audit chain does not reveal that the newest records were cut off, or a complete rebuild by a database administrator.
- The sandbox is a hardened container. It shares the host's kernel, and the runner can control Docker. Use gVisor or microVMs for shared use.
- There is one live policy, which belongs to Northstar. Other organisations can design policies, but cannot promote them.
- High availability, load over several machines and disaster recovery were not tested. Response times come from one laptop.
- The Helm chart and the Terraform configuration passed validation but were never applied. The CI workflow passed a syntax check but has never run on GitHub.
- Automated accessibility rules passed. Nobody tested the pages with a screen reader.
- No independent security test has taken place.

## Data

All people, companies and numbers are invented. Do not enter real identities, secrets or confidential designs.
