# Week 3 design notes | Read-only investigation pilot

This earlier design stops at human review. The [Week 3 one-pager](week3_one_pager.md)
sets the broader goal of applying an approved fix and independently verifying recovery.
The [project safety boundaries](../../AGENTS.md#safety-boundaries-for-all-agents)
apply throughout the workflow.

## Agent framework

| Field | Proposed design |
| --- | --- |
| Agent goal | Identify which workloads are affected, explain the best-supported cause and give the engineer a safe next step. |
| Where people use it | Start from a finding in OpsPilot Investigations or explicitly request a deeper investigation in the Assistant. Both open the same investigation record. |
| Steps | (1) Establish the alert and scope, (2) choose and run checks based on each result, then (3) pause for review and resume from the engineer's decision. |
| Tools | Five reads cover active alerts, related incidents and changes, workload configuration, registry events, and reviewed knowledge. The pilot uses sample data and has no external write tool. |
| State | After each step, save the investigation ID, scope, record versions, evidence references, attempted checks, remaining budget and pending decision in PostgreSQL. Resume across reloads for up to 24 hours of inactivity, recheck changed evidence and keep completed findings in the existing history. |
| Limits | Stay within the selected scope, never read secret values and never change a cluster or ticket. A planned change window or a similar past incident alone cannot establish the cause. |
| Human review | Show the evidence, uncertainty, proposed action and target. The engineer can accept the recommendation, request another check or escalate with a specific unanswered question. |
| Error recovery | Retry a transient error once, then try an independent source if one can answer the question. If evidence conflicts, a required source is unavailable or eight tool calls are exhausted, pause and explain what remains unknown. |
| Success measure | Time each case from starting the investigation to the engineer recording a decision. At least 8 of 10 cases should reach the expected decision in under five minutes, including escalation when the evidence is insufficient. |

The time and success rate are proposed targets. Measure the manual workflow on the
same cases to establish how much time the agent saves.

## What the agent decides

Start with the four `ImagePullBackOff` alerts on `aks-dev01`. The planned window for
`CHG004033` ended 11 minutes before the first alert. The sample records do not
establish when credentials changed or which workloads shared an identity.

| Observation | Next decision |
| --- | --- |
| Several namespaces report unauthorized pulls | Inspect the workload configuration to see whether they share a pull identity. |
| A workload uses a different identity | Check its registry events separately before including it in a shared fix. |
| The registry lookup times out | Retry once. If access still cannot be confirmed, ask the engineer for the missing evidence. |
| A different case reports a missing image tag | Check the image reference and tag guidance. Skip the credential investigation unless new evidence warrants it. |
| The engineer requests a recheck after a configuration change | Resume the same investigation, refresh affected observations and present an updated decision. |

## Implementation boundary

Keep the [Week 2 assistant and retrieval workflow](../week2/rag_database_architecture.md)
available for routine questions. Use the existing LangGraph runtime for the new
decision loop. GPT proposes one allowed tool call or a handoff at each step.
The backend checks scope, arguments and remaining calls before executing a tool.
Show the action taken, result and source in the UI.

Reuse alert queries, incident and change records, and the hybrid retriever.
Add synthetic workload configuration and registry events for the two missing
evidence sources. The [supervisor proposal](deep_agents_framework_usage.md)
describes a broader framework evaluation.
