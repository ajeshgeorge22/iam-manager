# Backup and recovery

PostgreSQL holds everything that matters: requests, designs, approvals, the audit trail, checkpoints and Keycloak's accounts.

```
docker compose exec -T postgres pg_dumpall -U postgres > backup.sql
docker compose exec -T postgres psql -U postgres < backup.sql     # into an empty volume
```

The bundle signing key is in the volume `bundle-key`. If it is lost, delete that volume. A new key is then created, and the policy must be promoted again. Vault runs in development mode and forgets everything on restart; `lab-setup` rebuilds it.

A backup contains password hashes and designs. Store it encrypted. The restore above was not part of the automated tests.
