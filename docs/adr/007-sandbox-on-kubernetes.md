# ADR 007: On Kubernetes, generated code runs in pods on gVisor

**Status:** accepted, December 2026

**Context.** On a developer machine the sandbox runner controls Docker, which amounts to administrator rights on the host. That is not acceptable on a shared cluster, and an ordinary container shares its kernel with the node.

**Decision.** The runner creates one pod for each job through the Kubernetes API. The pods live in a namespace of their own that accepts only restricted pods and has no network. They run on gVisor. The runner's rights end at that namespace. The same fixed templates are used in both places.

**Consequences.** Every node that runs jobs needs gVisor, and the chart needs the address of the control plane for its network rules. Without a sandbox the workflow stops and nothing can be approved. gVisor is not a proof against escape, so separate nodes and an independent test remain advisable.
