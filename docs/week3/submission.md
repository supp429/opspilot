[OpsPilot overview](https://github.com/supp429/opspilot/blob/main/README.md) · [Two-page PDF](OpsPilot-Week-3-Agentic-System.pdf)

# OpsPilot | Week 3 · From alert to verified recovery

OpsPilot is an agentic site reliability engineering (SRE) platform for Kubernetes and OpenShift.
On-call engineers use the dashboard and assistant to investigate failures, review evidence
and decide whether to approve a repair.

## Our Week 3 goal

Help an on-call engineer resolve 8 of 10 controlled failures in under five minutes each
through the dashboard, replacing manual troubleshooting with two Kubernetes MCP tools
and three triage checks, pausing for approval before a change and verifying recovery
afterward.

### Why couldn’t checkout pull its image?

**Live Kubernetes lab** · `kind-dev01` / `opspilot-lab` · `ALR-3000002` · 29 Dec 2026 UTC

| Time | What happened |
| --- | --- |
| 20:41:27 | **Detected and diagnosed.** The monitoring agent saw `ImagePullBackOff`. The triage agent matched `no such host` to the DNS runbook. The node could not resolve `registry.invalid`, so the image tag remained unverified. |
| 20:48:09 | **Proposed a repair.** The admin agent traced the pod through its ReplicaSet to the checkout Deployment. It showed the exact replacement of the invalid image reference with the working image pinned by digest. |
| 20:48:43 | **Approved and applied.** A local engineer authorized one change within a ten-minute window. After rechecking the target and evidence, `k8s-admin-agent` used a restricted service account and the Kubernetes Python SDK to apply a conditional image patch. |
| 20:48:47 | **Verified recovery.** The rollout finished, the old pod disappeared and the replacement passed its HTTP startup and readiness probes. |

**Observed result.** The investigation and approval log shows 7 minutes 20 seconds
from detection to verification, including about four seconds after approval. This case
exceeded the five-minute target. The ten-case success rate remains unmeasured.

## How agents choose the next check

A background scan and an explicit request in chat reach the same LangGraph supervisor.
It groups related alerts, ranks cases and assigns `k8s-triage-agent`. Each result
determines which check the specialist runs next or whether a human needs to intervene.

### Kubernetes MCP server

About once a minute, `k8s-monitoring-agent` starts
[`containers/kubernetes-mcp-server` v0.2.0](https://github.com/containers/kubernetes-mcp-server/tree/v0.2.0)
over standard input and output. OpsPilot uses the Python Model Context Protocol
(MCP) SDK and a reader restricted to the lab namespace.

| Tool or check | Owner | Purpose |
| --- | --- | --- |
| `pods_list_in_namespace` | MCP server | Read current pod and container status. Only a current `ImagePullBackOff` condition opens an alert. |
| `events_list` | MCP server | Match supporting events by pod UID. An old event alone cannot open an alert. |
| `get_pod_events` | OpsPilot | Recheck the pod UID, container, image and state before inspecting events. |
| `review_changes` | OpsPilot | Compare related change records with the failure. A planned window alone cannot prove a cause. |
| `search_runbooks` | OpsPilot | Retrieve reviewed guidance for the observed symptoms and retain its citations. |

All five operations are read-only. A clear signal leads directly to a runbook.
For ambiguous evidence, GPT can choose up to two next checks or request human review.
The live lab supervisor uses local rules. Only the separate admin agent can apply
the approved change.

### How the supervisor uses LangChain Deep Agents

On complex PostgreSQL sample cases, the supervisor can use `create_deep_agent`.
The model can only call `task` to delegate a symptom comparison, a timeline check
or a review of retrieved guidance. The backend binds each check to the investigation.
Each result informs the next choice, with a limit of two distinct checks and three
supervisor model calls.

In the saved sample investigation for `ALR-364742` on `aks-dev01`, the supervisor
used three calls.

1. **Symptoms.** Four namespaces reported unauthorized image pulls.
2. **Timeline.** The planned change window for `CHG004033` ended 11 minutes before
   the first alert. Incident `INC0041169` opened five minutes after it.
3. **Report.** The supervisor returned `REPORT`. The engineer still needs to check
   when the change ran and whether the workloads shared a pull identity. The planner
   can also request a `HANDOFF`. Conflicting pull errors always require human review.

**State.** LangGraph tracks signals, completed checks and remaining calls during triage.
PostgreSQL keeps assessments, evidence and approvals under one investigation ID.
Each fresh assessment preserves earlier findings.

**Error handling.** Rules take over if the planner times out or returns an invalid
choice. A changed target stops execution. If a patch result is unclear, the engineer
can recheck recovery without repeating the write.

**Try it.** Open an investigation, then ask “Run fresh triage” and “Compare the last
two assessments” in the top bar.

[Follow the live investigation](k8s_agents.md) · [Inspect the supervisor’s decisions](supervisor.md)
