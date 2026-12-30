# Installation

For the person who starts the platform on one machine.

## Start

You need Docker with about 8 GB of memory, Python 3.12 or later, and about 15 GB of free disk space. Nothing else has to be installed.

| Command | Result |
|---|---|
| `python scripts/dev.py up` | Core platform and sandbox |
| `python scripts/dev.py up --lab --observe` | Also the identity lab, Prometheus, Tempo and Grafana |
| `python scripts/dev.py demo` | Fills an empty database by running real workflows |
| `python scripts/dev.py users` | Sample people and their password |
| `python scripts/dev.py down` | Stops everything, keeps the data |
| `python scripts/dev.py reset` | Deletes this project's data after a confirmation |

The first start builds the images and takes several minutes. It also writes random passwords to `.env`, which Git ignores.

| Address | What |
|---|---|
| http://localhost:3000 | Application |
| http://localhost:3001, http://localhost:3002 | Store portal (OIDC, passkeys), supplier portal (SAML) |
| http://localhost:3003 | Grafana, user `admin`, `GRAFANA_PASSWORD` in `.env` |
| http://localhost:8080 | Keycloak |

All ports listen on `127.0.0.1` only.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `scripted` | `anthropic` uses a live model and needs `ANTHROPIC_API_KEY`. That adapter has never been run against the live service. |
| `LLM_MODEL` | `claude-opus-5-6` | Model for the live adapter |
| `RUN_COST_LIMIT_USD`, `RUN_TOKEN_LIMIT`, `RUN_TIME_LIMIT_SECONDS` | 5, 600,000, 1,800 | Limits for one run |
| `APPROVAL_REQUEST_HOURS`, `APPROVAL_VALID_HOURS` | 168, 72 | How long a request waits, and how long an approval can be used |
| `REQUESTS_PER_HOUR`, `CALLS_PER_MINUTE` | 30, 300 | Limits for one person |

These are environment variables of the services in [compose.yaml](../../compose.yaml).

## Update

1. Change the version in [compose.yaml](../../compose.yaml) or the lock file.
2. Run `python scripts/dev.py up --lab`, `python scripts/dev.py test` and `python scripts/drills.py`.
3. Do not rename a node of the workflow while runs are paused. Paused runs refer to nodes by name.
