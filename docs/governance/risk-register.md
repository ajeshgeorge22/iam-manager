# Risk register of the platform

Open risks of IAM Architect AI itself, as of December 2026. Risks of a customer design are in that design's security review. The technical threats behind them are in the [threat model](../security/threat-model.md).

"Owner" names the role that must decide in an organisation that adopts the platform. In this portfolio project nobody has accepted these risks formally.

| ID | Risk | Likelihood | Impact | Today | Next step | Owner |
|---|---|---|---|---|---|---|
| R1 | A live model gives plausible but wrong advice | High | High | Tests, design rules and a human decision. Quality was never measured. | Evaluate with labelled cases before connecting a model | Lead architect |
| R2 | Reviewers approve without reading | Medium | High | Failed checks first, two separate decisions | Second reviewer for a sample of approvals | Security governance |
| R3 | A mistake in a policy that no invariant describes | Medium | High | 25 invariants, simulator | Add an invariant after each finding | Policy owner |
| R4 | Escape from the sandbox container | Low | High | No network, no root, no capabilities. On Kubernetes also gVisor. | Separate nodes, independent test | Platform operations |
| R5 | Someone with control of Docker takes any workload identity | Low | High | Affects the local lab only, which the chart does not contain | Kubernetes attestation if the lab's pattern is adopted | Platform operations |
| R6 | A database administrator rewrites the audit trail | Low | High | Hash chain, numbering without gaps, signed anchors every hour | Send the logs to write-once storage | Audit |
| R7 | Confidential designs reach a model provider | Medium | High | Off by default, known secret patterns removed | Privacy review of the provider | Data protection |
| R8 | The signing key is lost or copied | Low | High | Only the promotion service can read it | HSM or key service | Platform operations |
| R9 | An agent keeps running after its owner has left | Medium | Medium | Suspended within 15 minutes if the registry names the owner's account | Name an account for every agent | Identity governance |
| R10 | Chart, Terraform and CI fail on first real use | Medium | Low | Chart tested on a local cluster, Terraform on an empty Keycloak. CI passed a syntax check only. | Trial installation in your environment | Platform operations |
