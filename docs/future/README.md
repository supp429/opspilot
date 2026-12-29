# Future enhancements

[Delivered work by week](../README.md) · [Original planning mind map](OpsPilot-future-work-mindmap.pdf)

This table tracks all open enhancements. **Planned** means the goal is agreed.
**Proposed** means the design is open for discussion. **Evaluate** means a decision
depends on a comparison or trial. A target week appears only when one has been discussed.

| Enhancement | Status | What remains |
| --- | --- | --- |
| [Investigation supervisor](deep_agents_framework_usage.md) | Evaluate · Week 3 candidate | If approved, trial Deep Agents on a shared registry failure using sample data and read-only tools. Compare it with the current LangGraph workflow before choosing a framework. |
| [Agent evaluations](deep_agents_framework_usage.md#evaluation-cases) | Planned · Week 4 | Test the assistant and triage agent for accuracy, citation support, scope, tool selection, latency and cost. Include follow-ups about other clusters. |
| Live cluster monitoring | Planned | Use Kubernetes and OpenShift MCP to read alerts, events, node health and inventory. Queue new or changed evidence for triage. |
| Application monitoring | Planned | Connect Dynatrace through MCP and relate application symptoms to the affected workloads and clusters. |
| Incident and change integration | Planned | Read ServiceNow team queues, incidents and changes through MCP. Track updates in OpsPilot and submit approved status changes, comments and triage notes. |
| Broader triage coverage | Planned | Add reviewed runbooks and resolved cases for more Kubernetes and OpenShift alert types. Check answers against known resolutions. |
| [Knowledge Agent](knowledge_agent.md) | Proposed | Draft runbook updates from confirmed resolutions. Give reviewers a queue for edits, approval and freshness checks. Index approved revisions with LangChain. |
| [Dependency tracing and impact analysis](graph_rag.md) | Planned | Trace workloads to shared resources and back to affected consumers, including those without alerts. Distinguish confirmed links from leads and recheck stale observations. |
| [Graph storage](graph_rag.md#storage-decision) | Evaluate | Compare PostgreSQL relationship tables with a dedicated graph database using the same dependency queries. Keep the storage and retrieval stack open source and self-hostable. |
| CVE monitoring and triage | Planned | Refresh the official Kubernetes feed, verify applicability against inventory and propose action for each affected cluster. Keep simulated matches separate from confirmed exposure. |
| [Human approval for writes](deep_agents_framework_usage.md#controls-before-execution) | Planned | Record the exact action and target, check incident and change requirements, and pause for human approval before every external write. Require a new decision if the proposal changes. |
| [Remediation and recovery verification](deep_agents_framework_usage.md#example-investigation-on-aks-dev01) | Planned | Start with one simulated alert. Review the proposed fix, perform a dry run, execute only the approved change and check fresh evidence. Keep unresolved cases open. |
| Change risk and capacity agents | Planned | Assess the impact of planned changes and identify capacity constraints before recommending an action. |
| Notifications and escalation | Proposed | Prepare alert and incident updates for email and Teams. Let operators review escalation to vendor support. |
| [Operations and administration views](../archive/frontend_assessment.md#navigation-and-knowledge-management) | Proposed | Evaluate dedicated Clusters, Changes, Vulnerabilities, Integrations and Settings views as the corresponding data and controls become available. |
| Decision models | Evaluate | Compare a model such as Jev with the existing rules on the same alerts. Test when to collect more evidence or escalate to a person. |
| Short-term memory | Evaluate | Test whether recent chat history is sufficient for follow-ups and agent handoffs. Decide what to retain per investigation, when it expires and what to clear on a scope change. |
| Chat history with authentication and authorization (AuthN/AuthZ) | Planned | With sign-in, move saved chats to PostgreSQL. Keep only the active chat in browser memory. Check ownership and access to linked records on every request. Test that users cannot read, resume or delete another user's chats. Define retention, deletion and cleanup of browser copies. Keep traces separate. |
| Observability, logging and tracing | Evaluate | Connect answer traces, structured logs and metrics across handoffs, retrieval, model calls and monitor runs. Trace a single investigation, identify slow or failed steps and exclude sensitive data. |

Update the relevant row as decisions change. When an enhancement ships, document
the delivered scope in its week folder and keep only remaining work here.
