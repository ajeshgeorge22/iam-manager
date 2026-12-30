# Monitoring and troubleshooting

## Watch

Grafana opens on the dashboard "IAM Architect AI". The alert rules are in [alerts.yaml](../../infra/helm/iam-architect/alerts.yaml). They are evaluated by Prometheus, but no one is notified: connect an Alertmanager for that.

| Alert | First steps |
|---|---|
| `ServiceDown` | `python scripts/dev.py status`, then `python scripts/dev.py logs SERVICE`. If OPA is down, every request is refused. That is intended. |
| `AuthorizationRefusalsHigh` | Open the audit page and look for events with the decision `denied`. One person or agent causing most of them suggests misuse or a wrong role. |
| `AuthorizationSlow` | Check processor load. OPA itself normally needs less than a millisecond. |
| `WorkflowsNeedAttention` | Open the request. The page names the check that failed. Revise the request or cancel it. |

Logs are JSON, one event per line. Every line of a request carries the same trace id, which also finds the trace in Tempo.

## When something fails

| Situation | What happens | What to do |
|---|---|---|
| Worker stops | Work continues from the last checkpoint when it returns | Nothing |
| OPA stops | All access is refused | Restart OPA. It loads the last valid signed bundle. |
| Redis is lost | People must sign in again. Waiting work is found again in PostgreSQL. | Nothing |
| Live policy is wrong | - | A release manager presses "Return to baseline" on the policy page |
| An AI agent misbehaves | - | Revoke it in the agent registry. The next call is refused, even with a valid token. |
| Audit chain is broken | The audit page names the first changed record | Treat it as an incident. Keep the database, and compare with the backup. |
| "Too many requests" | 30 designs per person and hour | Wait, or raise `REQUESTS_PER_HOUR` |

`python scripts/drills.py` causes the first two situations on purpose, plus a changed policy, an expired approval and a changed audit record, and checks the result. Run it only on a local installation.

## Start problems

| Message or symptom | Cause and fix |
|---|---|
| "Docker is required" or no connection to Docker | Start Docker Desktop |
| "port is already allocated" | Another program uses 3000 to 3003 or 8080. Stop it, or change the port in `compose.yaml`. |
| The web application did not answer | `python scripts/dev.py status`, then the logs of the service that is not healthy |
| Password authentication failed in PostgreSQL | `.env` was deleted while the data remained. Run `python scripts/dev.py reset` if the data may be lost. |
| A design stops with "not completed" for a policy test | The sandbox is missing. See the logs of `sandbox-runner`. |
