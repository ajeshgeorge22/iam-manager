# Runbooks

For the person on call. Each entry says how to recognise the problem, what to do first, and when it is over. Commands use the namespace `iam`.

## A maintenance job failed

`kubectl -n iam get jobs`, then `kubectl -n iam logs job/NAME`. The last line names the reason.

| Job | Message | Do this |
|---|---|---|
| `anchor` | "audit chain ... is broken at record N", "record N is missing", "not the one that was anchored" | [The audit trail was changed](#the-audit-trail-was-changed) |
| `anchor` | "an anchor ... was changed" | The same incident. The copy of the anchors in your log archive shows the original. |
| `directory` | Connection error or 401 | Nobody was suspended. Check the identity provider and the `iam-architect-directory` client. |
| `retention` | "the live policy comes from this request" | Not an incident. The request is kept until another policy is live. |
| `backup` | Any | Correct the cause today. Start it by hand: `kubectl -n iam create job backup-now --from=cronjob/backup` |

## The audit trail was changed

This means that someone with administrator rights on the database changed or removed records, or that a restore went back in time.

1. Do not repair anything. Stop changes: `kubectl -n iam scale deploy/web --replicas=0`.
2. Take a backup now and keep all existing backups out of the clean-up.
3. Find the last good point. The newest anchor that still matches gives its time and record number. Anchors are in the `anchors` volume and, as `audit_anchor` events, in the logs.
4. Compare the records after that point with the newest backup before the change.
5. Find out who had administrator access to the database. The audit log of the database server, not the one of this application, answers that.

Over when: the cause is known, access is corrected, and security has decided whether to restore. After a restore to an earlier time, old anchors no longer match. Move the file `anchors.jsonl` to the incident record, so that a new series begins.

## A wrong policy is live

1. A release manager presses "Return to baseline" on the policy page. The policy engine loads it within about 20 seconds.
2. If the site is not available: `kubectl -n iam scale deploy/opa --replicas=0` refuses all access until the policy is corrected.
3. The audit page shows who approved and who released it. Find out why the human-written tests did not catch it, and add a test to `policies/invariants` first.

## A key or password leaked

Replace the value in your secret store and in the Kubernetes Secret, then restart the services that use it.

| Leaked | Effect | Replace |
|---|---|---|
| Bundle signing key | Someone in the network could present a false policy | New RSA key in `iam-architect-signing`, public half in `bundlePublicKey`, then `helm upgrade`. Afterwards a release manager returns to the baseline or releases the approved policy again, because the stored bundle has the old signature. |
| `SESSION_KEY` | Useless without access to Redis | New value, restart `web`. Everyone signs in again. |
| `WEB_CLIENT_SECRET` | Someone could pose as the web application towards the identity provider | New secret in the identity provider and in `iam-architect-web`, restart `web` |
| `SANDBOX_KEY`, `PROMOTER_KEY` | Someone in the network could start jobs or ask for a release. Unapproved policies are still refused. | New value in every secret that has it, restart those services together |
| Database password | Access as that service | Set the new values and run `database-logins` again, see [Deployment](deployment.md#3-database). Then change the secret and restart the service. |
| Anchor key | False anchors could be signed | New Ed25519 key. Move `anchors.jsonl` to the incident record. |
| Backup private key | Old backups can be read | New age key, new `backup.recipient`. Delete old copies when new ones exist. |
| Model provider key | Cost, and use in your name | Revoke it at the provider, then replace it in `iam-architect-worker` |

## An AI agent misbehaves

Revoke it on the agent registry page. The next call is refused, even with a valid token. Then look at the audit page with the agent's name.

## Everything is refused

If the policy engine has no answer, all access is refused. That is intended.

1. `kubectl -n iam get pods -l app.kubernetes.io/name=opa`. "Not ready" means that it has no valid signed policy.
2. `kubectl -n iam logs deploy/opa`. A signature error means that the public key in the chart does not belong to the signing key.
3. `kubectl -n iam get pods -l app.kubernetes.io/name=promoter`. A new policy engine needs it once to load the policy. Running ones go on without it.

## The site is slow

Look at `iam_opa_decision_seconds` and `iam_http_request_seconds` by route. If processors are busy, raise `maxReplicas`. If only one route is slow, look at the database.

## Restore

See [Backup and recovery](backup-recovery.md).
