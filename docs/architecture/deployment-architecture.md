# Deployment architecture

<!-- diagram: 11-deployment -->
```mermaid
flowchart TB
  dev(["Browser on localhost"])
  subgraph host["Developer machine - Docker Compose profiles"]
    subgraph core["profile: core - always on"]
      web["web"]
      api["api"]
      worker["worker"]
      pg[("postgres + pgvector")]
      redis[("redis")]
      promo["promoter"]
      opa["opa"]
      kc["keycloak"]
    end
    subgraph sb["always on - no network"]
      runner["sandbox-runner"]
      job["job containers<br/>network none, read only, no root"]
    end
    subgraph labp["profile: lab"]
      ss["spire-server"]
      sa["spire-agent"]
      vault["vault"]
      inv["inventory-api"]
      portal["store-portal OIDC"]
      ven["supplier-portal SAML"]
      agent["replenishment-agent"]
    end
    subgraph obs["profile: observe"]
      otel["otel-collector"]
      prom["prometheus"]
      tempo["tempo"]
      graf["grafana"]
    end
  end
  llm["LLM provider API"]
  dev -->|"core publishes only web and keycloak"| web
  dev --> kc
  web --> api
  api --> pg & redis & opa
  api --> promo --> opa
  worker --> pg & redis & opa
  worker --> llm
  worker --> runner --> job
  sa --> ss
  agent --> sa
  agent --> inv --> opa
  portal --> kc
  ven --> kc
  agent --> vault
  api -.-> otel
  worker -.-> otel
  api & worker -.-> prom --> graf
  otel --> tempo --> graf
```
<!-- /diagram -->

Profiles exist because the whole stack does not fit comfortably on a 16 GB laptop. Memory was measured shortly after start with sample data.

| Profile | Services | Measured |
|---|---|---|
| (always on) | web, api, worker, promoter, postgres, redis, opa, keycloak, sandbox runner | 1.9 GB, plus up to 0.8 GB for each sandbox job |
| `lab` | SPIRE, Vault, sample services | 0.8 GB |
| `observe` | OpenTelemetry collector, Tempo, Prometheus, Grafana | 0.3 GB |

Agent runs, tokens, cost and traces are stored in PostgreSQL and exported through OpenTelemetry.

## On Kubernetes

```mermaid
flowchart LR
  user(["Browser"]) -->|TLS| ing["Ingress"]
  subgraph ns["namespace: iam, only restricted pods"]
    web["web x2"] --> api["api x2 to 6"]
    api --> opa["opa x2"]
    api --> promo["promoter x1"] --> opa
    worker["worker x2"] --> opa
    worker & api --> runner["sandbox-runner x2"]
    opa -->|signed policy| promo
    jobs["Jobs: migrate, directory,<br/>retention, anchor, backup"]
  end
  subgraph box["namespace: iam-sandbox, no network"]
    pod["Job pods on gVisor"]
  end
  subgraph deps["Provided by you"]
    pg[("PostgreSQL")]
    redis[("Redis")]
    idp["Identity provider"]
  end
  llm["LLM provider API"]
  ing --> web
  runner -->|Kubernetes API| pod
  web & api & worker --> redis
  api & worker & promo & jobs --> pg
  web & api & jobs --> idp
  worker -->|only this service may leave| llm
```

Each arrow is a network rule. Everything else is closed. Details and installation: [deployment guide](../operations/deployment.md).
