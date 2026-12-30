# ADR 006: A scripted model is the default

**Status:** accepted, December 2026

**Context.** No API credential was available, tests must be repeatable, and a new user should be able to try the platform without cost.

**Decision.** The interface to the model has two implementations. The default returns prepared text chosen by keywords. The other calls Claude. The rest of the platform does not know which one is active, and the interface shows a banner in scripted mode.

**Consequences.** Workflow, controls and demonstrations can be tested completely and for free. The project proves nothing about the quality of a live model, and the Claude adapter needs its own tests before use. See [Limitations](../limitations.md).
