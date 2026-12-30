# ADR 004: Generated policies must pass tests that people wrote

**Status:** accepted, December 2026

**Context.** If the same model writes a policy and its tests, both can contain the same mistake.

**Decision.** 25 invariants written by people run against every candidate, in the sandbox and again before promotion. They include refusals (another company, another region, a revoked agent) and accesses that must work. Agents cannot change them.

**Consequences.** Known kinds of mistakes are caught. In the demonstration, the first generated policy lets managers cross regions, and an invariant stops it. A mistake that no invariant describes still passes, so the list must grow with experience.
