# Limitations

What this project does not do, or does only in a simplified way. Read this before showing or using it. What an organisation must do before real use is in the [deployment guide](operations/deployment.md#7-before-real-use).

## Artificial intelligence

- **No live language model has been used.** The agents run with a scripted model: prepared text chosen by keywords in the request. Everything around it is real: the workflow, schema checks, policy engine, sandbox, approvals and audit. The application shows a banner while this mode is on, and the production settings refuse it unless it is explicitly allowed.
- The adapter for Claude exists and its response handling was tested with recorded forms of answers, never against the live service. The planned second adapter for OpenAI was not built.
- The evaluation cases show that routing, structure and controls work. They say **nothing about the quality of a language model's advice**. The keyword rules were adjusted while these same cases were being run, so 8 of 8 is not an independent result.
- Token and cost figures from scripted runs are estimates or zero, not a bill.
- Text that tries to change the agents' behaviour had no effect in a test. With a scripted model this proves the missing tools and the approvals, not the resistance of a live model.

## Production

- The chart was tested on a cluster of two machines simulated in Docker on one laptop. It was never installed in a cloud, under real load, or for longer than a few hours.
- PostgreSQL, Redis and the identity provider are not part of the chart. On the test cluster each had one copy, so losing them was not tested.
- The promotion service runs as one copy by design. While it restarts, no policy can be released, and a new copy of the policy engine cannot start. Running ones continue.
- Traffic from the ingress to the web application is not encrypted inside the cluster. All other traffic between the services is.
- The backups are in the same cluster until you copy them elsewhere, and the two databases are not saved at the same moment.
- The audit trail is anchored once an hour. A database administrator could still change records of the last hour unnoticed. The anchors only help if the logs are sent to a store that this person cannot change.
- The signing key is a file from a Kubernetes Secret, not in an HSM.
- When an agent's owner leaves, the agent is suspended by a job that runs every 15 minutes, not at once. Agents without a named owner account are reported but not suspended.
- The Terraform configuration was applied to an empty test Keycloak only, and uses one resource type that its provider will replace. The CI and release workflows passed a syntax check but have never run on GitHub.
- The scan of the container images lists weaknesses in Debian packages for which no fix exists yet. See [Test results](security/security-test-results.md#scans).

## Platform

- There is one live policy, which belongs to the organisation in `policyOwner`. Others can design policies, but cannot promote them.
- After someone leaves, new sign-ins fail at once. An access token that already exists stays valid for up to five minutes in services that do not check the account.
- The ten design agents share the worker's identity. Only the lab's autonomous agent has its own.
- "On behalf of a person" is not shown with token exchange. The agent acts under its own identity, and the registry names its owner.
- On a developer machine the sandbox is a hardened container that shares the host's kernel, and its runner can control Docker. On Kubernetes it runs on gVisor, and the runner can only manage jobs in one namespace.
- Response times come from one laptop.
- Automated accessibility rules passed. Nobody tested the pages with a screen reader.
- **No independent security test has taken place.** All attacks in the test results were chosen by the author of the code.

## Identity lab

The lab is for demonstrations on one machine and is never part of a production installation.

- Vault runs in development mode: unsealed, in memory and without TLS.
- Traffic inside the local network is not encrypted, and Keycloak runs in development mode over HTTP.
- SPIRE recognises containers by their Docker labels. Whoever controls Docker can therefore obtain any identity.
- The passkey demonstration uses Chrome's virtual security key, not a physical one.
- A SAML login at the supplier portal is tied to a request the portal made, but not to the same browser.

## Data

All people, companies and numbers are invented. Do not enter real identities, secrets or confidential designs before the steps in the deployment guide are done.
