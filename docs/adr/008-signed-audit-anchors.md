# ADR 008: Signed anchors protect the audit trail from its own database

**Status:** accepted, December 2026

**Context.** A hash chain shows that one record was changed. It does not show that the newest records were cut off, or that a database administrator computed the whole chain again.

**Decision.** A job checks the chain every hour, signs its current end with an Ed25519 key that the database never sees, and writes the result to a separate volume and to the logs. Each run also compares the database with all earlier anchors. A blockchain or an external time stamp service was not needed for this purpose.

**Consequences.** A change is found within an hour. It cannot be found if the same person also controls the anchor key and the place where the logs are kept, so these belong to someone else. After a restore to an earlier time a new series of anchors must begin.
