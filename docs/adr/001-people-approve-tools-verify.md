# ADR 001: Agents propose, tools verify, people approve

**Status:** accepted, December 2026

**Context.** A language model can write a convincing design that is wrong, and text in a request can manipulate it. Identity systems decide who gets access, so a mistake has a high cost.

**Decision.** Agents only write drafts. OPA decides access. Code checks schemas, rules and policies. A person approves. There is no tool with which an agent could approve, publish or read a secret.

**Consequences.** A manipulated agent can produce a bad draft, but cannot put it into effect. Every design needs a person, which takes time. The quality of the review becomes the most important control, so the approval page shows failed checks first.
