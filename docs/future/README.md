# Future enhancements

[Delivered work by week](../README.md) · [Original planning mind map](OpsPilot-future-work-mindmap.pdf)

This table tracks all open enhancements. **Planned** means the goal is agreed.
**Proposed** means the design is open for discussion. **Evaluate** means a decision
depends on a comparison or trial. A target week appears only when one has been discussed.

| Enhancement | Status | What remains |
| --- | --- | --- |
| [Supervisor expansion](deep_agents_framework_usage.md) | Planned | Extend the [Week 3 supervisor](../week3/supervisor.md) with verified cross-cluster dependencies, additional specialists and production controls. Evaluate cost and outcomes against local coordination before expanding scope. |
| [Agent evaluations](deep_agents_framework_usage.md#evaluation-cases) | Planned · Week 4 | Test the assistant and triage agent for accuracy, citation support, scope, tool selection, latency and cost. Include follow-ups about other clusters. |
| [Broader cluster monitoring](k8s_agents.md#broader-cluster-coverage) | Planned | Extend [live monitoring](../week3/k8s_agents.md) to other workload conditions. Review scope and permissions before adding node health and inventory. |
| [Registry and DNS checks](k8s_agents.md#registry-and-dns-checks) | Evaluate | Confirm node DNS resolution and verify manifests through a separately approved read-only integration. |
| [Persistent Kubernetes MCP server](k8s_agents.md#persistent-kubernetes-mcp-server) | Planned · Required for production | Deploy the MCP server as a persistent Kubernetes workload. Connect `k8s-monitoring-agent` over Streamable HTTP and test reconnection after a server restart. |
| [Prometheus and Alertmanager](k8s_agents.md#future-prometheus-integration) | Planned | Collect published alerts and configure triage triggers by environment, cluster and alert type. Correlate reports with Kubernetes observations without duplicating investigations. |
| Application monitoring | Planned | Connect Dynatrace through MCP and relate application symptoms to the affected workloads and clusters. |
| Incident and change integration | Planned | Read ServiceNow team queues, incidents and changes through MCP. Track updates in OpsPilot and submit approved status changes, comments and triage notes. |
| Broader triage coverage | Planned | Add reviewed runbooks and resolved cases for more Kubernetes and OpenShift alert types. Check answers against known resolutions. |
| [Knowledge Agent](knowledge_agent.md) | Proposed | Draft runbook updates from confirmed resolutions. Give reviewers a queue for edits, approval and freshness checks. Index approved revisions with LangChain. |
| [Dependency tracing and impact analysis](graph_rag.md) | Planned | Trace workloads to shared resources and back to affected consumers, including those without alerts. Distinguish confirmed links from leads and recheck stale observations. |
| [Graph storage](graph_rag.md#storage-decision) | Evaluate | Compare PostgreSQL relationship tables with a dedicated graph database using the same dependency queries. Keep the storage and retrieval stack open source and self-hostable. |
| CVE monitoring and triage | Planned | Refresh the official Kubernetes feed, verify applicability against inventory and propose action for each affected cluster. Keep simulated matches separate from confirmed exposure. |
| [Production approvals](deep_agents_framework_usage.md#controls-before-execution) | Planned | Extend the [local approval flow](../week3/k8s_agents.md#where-a-human-takes-over) with authenticated approvers, authorization and incident and change checks. |
| [Broader remediation](deep_agents_framework_usage.md#example-investigation-on-aks-dev01) | Planned | Expand beyond the single lab image change. Define approved operations, separate rollback decisions and application health checks for each workload. Measure the [Week 3 target](../week3/submission.md#our-week-3-goal). |
| Change risk and capacity agents | Planned | Assess the impact of planned changes and identify capacity constraints before recommending an action. |
| Notifications and escalation | Proposed | Prepare alert and incident updates for email and Teams. Let operators review escalation to vendor support. |
| [Operations and administration views](../archive/frontend_assessment.md#navigation-and-knowledge-management) | Proposed | Evaluate dedicated Clusters, Changes, Vulnerabilities, Integrations and Settings views as the corresponding data and controls become available. |
| Decision models | Evaluate | Compare a model such as Jev with the existing rules on the same alerts. Test when to collect more evidence or escalate to a person. |
| Short-term memory | Evaluate | Test whether recent chat history is sufficient for follow-ups and agent handoffs. Decide what to retain per investigation, when it expires and what to clear on a scope change. |
| Assistant conversation sidebar | Proposed | Previous chats are hidden behind **History**. Explore a collapsible sidebar like those in ChatGPT and Codex, with each user’s recent chats listed beside the active conversation. Let users switch between chats, resume a thread or start a new chat without leaving the Assistant. |
| Chat history with authentication and authorization (AuthN/AuthZ) | Planned | With sign-in, move saved chats to PostgreSQL. Keep only the active chat in browser memory. Check ownership and access to linked records on every request. Test that users cannot read, resume or delete another user's chats. Define retention, deletion and cleanup of browser copies. Keep traces separate. |
| Observability, logging and tracing | Evaluate | Connect answer traces, structured logs and metrics across handoffs, retrieval, model calls and monitor runs. Trace a single investigation, identify slow or failed steps and exclude sensitive data. |

Update the relevant row as decisions change. When an enhancement ships, document
the delivered scope in its week folder and keep only remaining work here.
