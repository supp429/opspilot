# Deep Agents framework usage

## Direction for OpsPilot

**Agreed goal (Option C).** OpsPilot independently investigates a failure, proposes
a remediation and asks an operator to approve it. After approval, it executes the
agreed action on the approved target and verifies recovery using fresh evidence.
If verification fails, the investigation stays open.

**Framework recommendation.** Keep LangGraph as the orchestration runtime. Evaluate
LangChain Deep Agents as a supervisor for investigations where the next check depends
on what the previous check revealed. Start with a read-only pilot using sample data.
The framework choice is still open. OpsPilot currently makes no changes to clusters
or external systems.

## Which requests need a supervisor?

| Operator request | How OpsPilot should handle it |
| --- | --- |
| Is this issue happening in other clusters? | Query active alerts with the same name in the permitted environments. Return a short answer, preserve the original cluster and skip model calls. |
| Why is this workload in `ImagePullBackOff`? | Use the existing LangGraph triage workflow and [hybrid knowledge search](../week2/rag_database_architecture.md) to present observed symptoms, likely cause, citations and checks. |
| Did a shared registry change cause these failures? What else could be affected? | Let a supervisor plan the investigation, delegate independent checks and revise the plan as evidence arrives. |

The current triage graph follows `load_context → correlate → reason → rank`.
Keep this predictable path for routine triage and the existing background monitor.
Use the same escalation criteria for a background alert and an operator request.
For example, escalate when several workloads fail together and the available
records cannot establish whether they share a dependency.

## Proposed architecture

```mermaid
flowchart TD
    Chat[OpsPilot assistant] --> Route{What evidence is needed?}
    Monitor[Background monitor] --> Triage[LangGraph triage]
    Route -->|Direct lookup| Lookup[Scoped record query]
    Route -->|Routine triage| Triage
    Route -->|Open investigation| Supervisor[Deep Agents supervisor]
    Triage -->|Unresolved dependency question| Supervisor
    Lookup --> DB[(PostgreSQL)]
    Triage --> DB
    Supervisor --> Cluster[Cluster investigation]
    Supervisor --> Changes[Incident and change analysis]
    Supervisor --> Knowledge[Knowledge retrieval]
    Supervisor --> CVE[CVE assessment]
    Cluster --> MCP[Kubernetes and OpenShift MCP]
    Changes --> SN[ServiceNow]
    Knowledge --> DB
    CVE --> Feed[Official CVE feed and inventory]
    Supervisor --> Plan[Remediation proposal]
    Plan --> Review{Operator decision}
    Review -->|Decline or revise| Hold[Stop and record decision]
    Review -->|Approve| Execute[Execute approved action]
    Execute --> Verify[Verify recovery with fresh evidence]
```

The diagram shows the target design. The pilot would use simulated records for
cluster and change evidence and stop at the proposal. Live integrations and the
execution path are future work.

## Why evaluate Deep Agents?

[Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview) builds on
LangChain and LangGraph. Its planning tools let a supervisor split an investigation
into tasks. Subagents can examine different sources independently, and a virtual
filesystem can hold intermediate findings during long investigations. The
[MIT-licensed SDK](https://github.com/langchain-ai/deepagents) can run inside
OpsPilot's own backend with a hosted model.

The tradeoff is additional model calls, latency and variability in the selected
tools. Start by exposing existing read-only functions as narrowly scoped tools.
If a complete graph needs to run as a [compiled subagent](https://docs.langchain.com/oss/python/deepagents/subagents),
adapt its inputs and findings to the required `messages` state. The current triage
graph uses its own alert and finding fields.

## Example investigation on `aks-dev01`

Four sample alerts report unauthorized image pulls in `payments`, `search`,
`orders` and `catalog`. The planned window for registry credential rotation
`CHG004033` ended at 20:54. The first alert fired at 21:05 and incident
`INC0041169` opened at 21:10. The actual rotation time is unknown.

1. **Check the scope.** Compare firing and acknowledged alerts across eligible
   clusters. In the sample snapshot, all four matches are on `aks-dev01`.
2. **Test the shared dependency hypothesis.** Identify the registry, repository
   and pull identity used by each workload. If the identities differ, investigate
   them separately. If inventory is unavailable, state which links remain unverified.
   The [Graph RAG proposal](graph_rag.md) illustrates this with hypothetical inventory.
3. **Compare the evidence.** Check the change record, registry events and the
   relevant runbook. Resolved case `CASE-101` describes a similar AKS development
   failure. Its cluster is unspecified. Use it to choose a check. The current
   cause still needs independent verification.
4. **Propose a targeted fix.** If evidence confirms an outdated credential
   reference, identify the affected workload, proposed correction, risk and
   rollback plan. Present the evidence for operator review.
5. **Verify the outcome.** After an approved correction, check that each affected
   workload pulls its image, pods become Ready and new pull errors stop. Report
   any remaining failures.

## Memory and evidence

| Information | Where it belongs |
| --- | --- |
| Alerts, incidents, changes and versioned triage evidence | PostgreSQL operational records and investigation history |
| Reviewed runbooks and resolved cases | PostgreSQL hybrid search with pgvector and pg_textsearch |
| Working notes for one investigation | Temporary, isolated Deep Agents workspace |
| State needed to pause and resume approval | LangGraph checkpoints |
| Persistent operator preferences | Revisit if a concrete need emerges. The pilot needs no separate memory service. |

## Controls before execution

- Enforce cluster and environment access in the backend. Give each specialist an
  explicit list of read-only tools. Keep shell access, credentials and unrestricted
  filesystem access out of the pilot.
- Bound investigation time, model usage and tool calls. When a limit is reached,
  summarize what was verified and what is still unknown.
- Record tool choices, source IDs, evidence timestamps and costs. Preserve the
  operator's decision, the approved target and the verification result.
- Before enabling writes, use a [human approval interrupt](https://docs.langchain.com/oss/python/deepagents/human-in-the-loop)
  with a durable checkpoint. The executor must enforce the approved action and
  target. A revised proposal requires another review.

## Proposed rollout and evaluation

| Milestone | Scope |
| --- | --- |
| Week 2 baseline | Cited hybrid retrieval, structured assistant replies and repeatable LangGraph triage. |
| Week 3 candidate | Trial a read-only supervisor on a sample shared-registry investigation, subject to framework approval. |
| Week 4 agent evaluations | Run the same sample cases against the existing workflow and the pilot. Compare correctness, citation support, tool selection, unnecessary calls, latency and cost. |
| Later | Expand specialist coverage and introduce approved execution with recovery verification in stages. |

Include the cross-cluster follow-up as a regression case. The assistant should
answer directly without repeating triage. Test a second snapshot with an
acknowledged match on another cluster, and a third with a match outside the
operator's permitted environment. The supervisor earns a place in OpsPilot if it
improves complex investigations while preserving these simple, scoped behaviors.
