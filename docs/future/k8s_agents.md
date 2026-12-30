# Kubernetes monitoring and investigation enhancements

[Week 3 implementation](../week3/k8s_agents.md) · [Original mind map](OpsPilot-future-work-mindmap.pdf) · [Safety boundaries](../../AGENTS.md#safety-boundaries-for-all-agents)

## Persistent Kubernetes MCP server

**Required for production.** Run the Kubernetes MCP server as a persistent
workload in Kubernetes. `k8s-monitoring-agent` will connect to its endpoint over Streamable
HTTP. The server runs independently of the monitoring cycle. The Week 3 lab
continues to launch a local stdio process for each scan.

Keep the monitoring identity read-only and enforce the approved cluster and
namespace scope across reconnects. Test two consecutive scans against the
running server, then restart it. During the outage, show the last successful
observation as stale. After reconnection, unchanged evidence must leave the
existing investigation intact.

## Registry and DNS checks

Evaluate read-only DNS checks from the affected node's network and a registry
manifest lookup for the exact repository, tag or digest. Agree on the permitted
endpoints, identity and access scope first. A failed lookup, denied request or
unreachable registry leaves the tag unverified. Keep credential handling outside
the agent. The current lab uses Kubernetes observations only.

## Future Prometheus integration

Week 3 uses pod status and Kubernetes events. A later integration will let
`k8s-monitoring-agent` collect published alerts from [Alertmanager](https://prometheus.io/docs/alerting/latest/alertmanager/).

**Agreed policy.** Configure the trigger by environment, cluster and alert type.
Both sources can contribute evidence. One source starts automatic triage for
a given failure. Engineers can still request an investigation on demand.

| Policy | What starts triage | Example with a five-minute Prometheus rule |
| --- | --- | --- |
| Wait for Alertmanager | The first scan that sees the mapped alert active and unsuppressed. | Keep the pod failure as evidence. If it clears before the rule fires, skip automatic triage. |
| Investigate immediately | The first scan that confirms the configured condition in current pod status. | Investigate the failing image pull on detection. Attach the matching published alert to the same investigation when it arrives. |

**Proposed defaults and precedence.** Check cluster settings first, then environment
settings, then fleet settings. Within each scope prefer a specific alert type.
With no override, wait for Alertmanager when a rule covers this failure and use
direct Kubernetes detection otherwise. A source outage must never silently change
the selected policy. Show which policy triggered each investigation.

## Published alert handling

- Start with [GET /api/v2/alerts](https://github.com/prometheus/alertmanager/blob/main/api/v2/openapi.yaml)
  behind a [read-only access boundary](https://prometheus.io/docs/operating/security/#alertmanager).
  Limit the endpoint to the approved scope. Label filters alone cannot enforce access.
- Preserve the source, fingerprint, start time, severity and suppression state.
  A silence cannot establish recovery. Never modify alerts or silences.
- Attach a second report only when the cluster, namespace, resource identity,
  condition and failure interval agree. Preserve workload-level alerts at their
  original scope. Flag ambiguous matches for review.
- Test both arrival orders, rule delays, silences, outages and policy overrides.
  Expect one initial investigation per confirmed failure and no false recovery.

## Broader cluster coverage

Evaluate additional workload conditions, [cluster-wide node health](https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/)
and inventory separately. Review permissions before expanding beyond the lab namespace.
