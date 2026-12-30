# ADR 002: An approval names one version and its hash

**Status:** accepted, December 2026

**Context.** If an approval belongs to a "design", someone can change the design after it was approved.

**Decision.** Versions never change. The browser sends the SHA-256 of what the reviewer saw. The server compares it, stores it with the approval, and the promotion service calculates it again from the stored content. Approvals can be used for 72 hours.

**Consequences.** Any edit needs a new approval. A change made directly in the database is refused at promotion, which the drill `tamper` shows. A person who controls both the database and the promotion service could still get around this.
