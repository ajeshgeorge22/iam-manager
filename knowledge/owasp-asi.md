---
id: OWASP-ASI
title: OWASP Top 10 for Agentic Applications (summary)
version: 2026 summary 1
url: https://genai.owasp.org/
---
## Goal hijack
Content that an agent reads can change what it tries to do. Treat documents and tool results as data, and limit what the agent can do even when it is misled.
## Tool misuse
An agent can use a permitted tool in a harmful way. Allow few tools, validate arguments and require a person for high-impact actions.
## Identity and privilege abuse
Agents that share credentials or inherit a person's full access cannot be limited or traced. Give each agent its own identity, narrow scope, an owner and an expiry.
## Rogue agents and shutdown
Keep a registry of agents and a tested way to stop one immediately.
