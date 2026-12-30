# Interface design

The finished application is shown in the [README](../README.md) with real screenshots. [design/dashboard-concept.html](design/dashboard-concept.html) is the concept from before the build, with sample data.

## 1. Direction

The reference supplied for this project is a dark security-operations dashboard: icon sidebar, headline numbers, a central live map, a recommendations panel and a detailed table. This design keeps that structure and changes the content, layout details, colours and branding, so it does not copy another company's product.

| Reference | This project |
|---|---|
| Agents flow through a gateway to connected apps | Specialists flow through the **tool gateway** to OPA, Keycloak, SPIRE, Vault, sandbox and knowledge base |
| Users, agents, servers, tools | Active workflows, high-risk findings, pending approvals, packages completed |
| Recommendations | **Needs your decision**: approvals, clarifications and blocking findings |
| Agent table | Architecture requests, with status, risk, stage and cost |

The central map is not decoration. It shows which agents are running, which tool each one called and what was denied. Selecting a node filters the table.

## 2. Visual rules

- Dark theme by default, with a light theme for printing and bright rooms.
- Violet is the single accent, for selection and primary actions.
- Green, amber and red mean status only, always with an icon or word.
- System fonts. Monospace only for ids, hashes and policy code.
- Motion only for running work, and off when the user prefers reduced motion.

## 3. Pages

| Page | Main question it answers | Key elements |
|---|---|---|
| Dashboard | What needs my attention? | Headline numbers, live map, decisions, recent requests |
| Architecture workbench | How do I ask for a design? | Requirement editor, templates, domains, constraints, live run |
| Agent monitoring | What are the agents doing and costing? | Timeline, tool calls, denials, errors, tokens, trace id |
| Design studio | What is the proposed architecture? | Interactive diagram, trust boundaries, sequence views, ADRs |
| Policy workbench | Does this policy do what we want? | Rego, versions, test results, decision simulator |
| Security review | What could go wrong? | Threat model, risk register, controls, standards |
| Governance and approval | Should I approve this exact version? | Diff, failed checks first, hash, expiry, comments |
| Implementation workbench | What was built, and did it pass? | Files, sandbox results, promotion |
| Roadmap | How do we get there? | Waves, dependencies, milestones, KPIs |
| Agent registry | Which AI agents exist, and who owns them? | Owner, scope, expiry, credential status, revoke |

The agent registry is an addition to the nine specified pages. Without it, the AI-agent identity features would have no screen.

## 4. Honest status

These rules protect the credibility of the demo:

1. Each integration shows **Live**, **Simulated** or **Offline**.
2. Recorded LLM responses show a persistent banner.
3. A check that did not run says **Not completed**, and never appears as passed.
4. An approval screen lists failed and skipped checks before the approve button.
5. Empty pages say what to do next instead of showing invented data.
