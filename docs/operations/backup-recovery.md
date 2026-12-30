# Backup and recovery

For the people who operate the platform. PostgreSQL holds everything that matters: requests, designs, approvals, the audit trail, checkpoints and Keycloak's accounts.

## On Kubernetes

The job `backup` writes one encrypted file for each database to the volume `backups`, every night at 01:40, and keeps 14 days. The cluster holds only the public key, so nobody who copies the files can read them. The alert `BackupTooOld` fires after 36 hours without a success.

**You must add two things.** Copy the volume to another location, because it is in the same cluster as the data. And use the point-in-time recovery of your database service, because with these files alone you lose up to one day.

The databases are saved one after the other, not at the same moment. A person who was added in between can be missing in one of them.

### Restore

1. Start an empty PostgreSQL server and run `database-logins`, see [Deployment](deployment.md#3-database).
2. Run the `ops` image with the volume `backups`, the private key as a file, and `PGHOST` pointing to the new server:

   ```
   AGE_KEY_FILE=/key/age.txt restore /backups/iam-20261230T014000Z.dump.age iam
   ```

   It compares the checksum first, and refuses to write into a database that already has tables. Repeat it for `keycloak`.
3. Check the audit chain and the row counts before anyone signs in.
4. Point the secrets to the new server and restart the services. Remove the private key from the cluster.
5. Anchors made after the backup no longer match. Follow the last paragraph of [The audit trail was changed](runbooks.md#the-audit-trail-was-changed).

`python scripts/cluster_checks.py restore` does all of this on the test cluster and compares the result with the original. A complete job is in that script. Restoring the small test data took seconds. Measure it with your own amount of data.

## On one machine

```
docker compose exec -T postgres pg_dumpall -U postgres > backup.sql
docker compose exec -T postgres psql -U postgres < backup.sql     # into an empty volume
```

This file is not encrypted and contains password hashes and designs. The two commands were not part of the automated tests.

## Keys and other data

| Item | If it is lost |
|---|---|
| Bundle signing key | Create a new one and release the policy again, see the [runbook](runbooks.md#a-key-or-password-leaked). Locally, delete the volume `bundle-key`. |
| Backup private key | **The backups cannot be read.** Keep two copies outside the cluster. |
| Volume `anchors` | Older signed anchors are gone. They are also in the logs as `audit_anchor` events. Send those to a log archive that nobody can change. |
| Volume with the live policy | The promotion service still has the approved versions in the database. A release manager releases one again. |
| Redis | People sign in again. Waiting work is found again in PostgreSQL. |
| Vault in the lab | It forgets everything on restart, and `lab-setup` rebuilds it |
