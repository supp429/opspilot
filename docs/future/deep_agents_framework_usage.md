# Deep Agents framework usage

## Direction for OpsPilot

**Agreed goal.** OpsPilot independently investigates a failure, proposes
a remediation and asks an operator to approve it. After approval, it executes the
agreed action on the approved target and verifies recovery using fresh evidence.
If verification fails, the investigation stays open.

**Central ownership with selective intelligence (C2).** Every investigation
starts with the LangGraph supervisor. It prioritizes work, delegates Kubernetes
triage, evaluates the findings and tracks the case through the approval and
verification stages. The [Week 3 implementation](../week3/supervisor.md)
uses LangChain Deep Agents selectively for complex sample investigations.

**Hierarchical intelligence.** The supervisor assigns objectives. Specialists
choose checks within their allowed scope, return findings and identify missing
evidence. Delegation never expands permissions. Monitoring stays deterministic.
Only the [Week 3 executor](../week3/k8s_agents.md#where-a-human-takes-over)
can apply an individually approved lab image change.

## Routing

| Request | Handling |
| --- | --- |
| Is this issue happening in other clusters? | Direct scoped comparison. No investigation, model call or RAG lookup. |
| Run fresh triage for an alert | The supervisor assigns the specialist and keeps the existing investigation identity. |
| Investigate conflicting symptoms or failures across namespaces | The supervisor can delegate additional evidence checks. Conflicting pull errors require human review. |

## Target architecture

```mermaid
flowchart TD
    Chat[OpsPilot assistant] --> Route{Investigation needed?}
    Route -->|No| Lookup[Scoped lookup]
    Lookup --> DB[(PostgreSQL)]
    Collector["k8s-monitoring-agent"] -->|Alert records| DB
    DB -->|Active alerts| Worker[Background triage worker]
    Worker --> Supervisor[Investigation supervisor]
    Route -->|Yes| Supervisor
    Dashboard[Dashboard and record actions] --> Supervisor
    Supervisor <-->|Assignment and findings| Triage["k8s-triage-agent"]
    Supervisor <-->|Complex evidence| Planner[Deep Agents]
    Planner <--> Checks[Scoped evidence checks]
    Planner <-.-> Future[Future incident, change, knowledge and CVE specialists]
    Supervisor <-->|Versioned findings| DB
    Supervisor --> Plan[Remediation proposal]
    Plan --> Review{Human decision}
    Review -->|Decline or revise| Hold[Stop and record decision]
    Review -->|Approve| Execute[Dedicated executor]
    Execute --> Verify[Check fresh recovery evidence]
    Verify -->|Outcome| Supervisor
```

Production integrations and broader execution remain future work.
The [original pilot](week3_agent_framework.md) records an earlier design.

## Why Deep Agents?

[Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview) builds on
LangChain and LangGraph. Its planning tools let a supervisor split an investigation
into tasks. Subagents can examine different sources independently, and a virtual
filesystem can hold intermediate findings during long investigations. The
[MIT-licensed SDK](https://github.com/langchain-ai/deepagents) can run inside
OpsPilot's own backend with a hosted model.

The tradeoff is additional model calls, latency and variability in the selected
tools. Week 3 limits the planner to scoped, read-only delegates.
If a complete graph needs to run as a [compiled subagent](https://docs.langchain.com/oss/python/deepagents/subagents),
adapt its inputs and findings to the required `messages` state. The current triage
graph uses its own alert and finding fields.

## Example investigation on `aks-dev01`

Four sample alerts report unauthorized image pulls in `payments`, `search`,
`orders` and `catalog`. The planned window for registry credential rotation
`CHG004033` ended at 20:54. The first alert fired at 21:05 and incident
`INC0041169` opened at 21:10. The actual rotation time is unknown.

The following target workflow extends the current sample checks with future
inventory and execution capabilities.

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
| Working notes for one investigation | Ephemeral per-case session |
| State needed to pause and resume approval | PostgreSQL approval ledger. Evaluate checkpoints for longer workflows. |
| Persistent operator preferences | Revisit if a concrete need emerges. The pilot needs no separate memory service. |

## Controls before execution

- Enforce cluster and environment access in the backend. Give each specialist an
  explicit list of read-only tools. Keep shell access, credentials and unrestricted
  filesystem access out of the pilot.
- Bound investigation time, model usage and tool calls. When a limit is reached,
  summarize what was verified and what is still unknown.
- Record tool choices, source IDs, evidence timestamps and costs. Preserve the
  operator's decision, the approved target and the verification result.
- For future multi-step approvals, evaluate a [human approval interrupt](https://docs.langchain.com/oss/python/deepagents/human-in-the-loop)
  with a durable checkpoint. The executor must enforce the approved action and
  target. A revised proposal requires another review.

## Evaluation cases

Use the [enhancement tracker](README.md) for the pilot and evaluation schedule.
Compare the same sample cases with rules and Deep Agents coordination. Measure correctness, citation support, tool selection, unnecessary
calls, latency and cost.

Include the cross-cluster follow-up as a regression case. The assistant should
answer directly without repeating triage. Test a second snapshot with an
acknowledged match on another cluster, and a third with a match outside the
operator's permitted environment. Before expanding the supervisor's scope, verify
that it improves complex investigations while preserving these direct answers.
