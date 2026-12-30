# Investigation supervisor

[Week 3 Kubernetes workflow](k8s_agents.md) · [Future architecture](../future/deep_agents_framework_usage.md)

The supervisor owns every investigation. It assigns the technical work to
`k8s-triage-agent`, decides whether to request further checks, and follows the
case through human review and recovery. An ordinary information request can
still use a direct record lookup.

```mermaid
flowchart TD
    Trigger[Background scan, dashboard, record or Assistant] --> Supervisor[LangGraph supervisor]
    Supervisor --> Group[Group active alerts and prioritize new work]
    Group --> Triage[Kubernetes triage specialist]
    Triage --> Select{More checks needed?}
    Select -->|Routine| Save[Save assessment]
    Select -->|Complex sample with GPT| Deep[Deep Agents]
    Deep -->|Scoped checks or handoff| Save
    Select -->|Lab or local mode| Rules[Local checks]
    Deep -->|Failure or limit| Rules
    Rules --> Save
    Save --> DB[(PostgreSQL investigation history)]
```

## Try it from the Assistant

1. Ask **Run fresh triage for ALR-364742**.
2. Open the investigation for **Registry access denied** on `aks-dev01`.
3. Expand the supervisor entry. Check which evidence it reviewed, which mode
   ran, and whether an engineer needs to intervene.
4. In the top bar, ask **Run fresh triage**, then **Compare the last two
   assessments**. Both assessments retain their evidence under one investigation ID.

Four namespaces report rejected image pulls. The planned window for
`CHG004033` ended 11 minutes before the first alert. Incident `INC0041169`
opened five minutes after it. An engineer still needs to confirm when the
change ran and whether the workloads share a pull identity.

## When the supervisor uses a model

Routine assignment requires zero supervisor model calls. Additional review
covers conflicting pull errors, image pulls across namespaces, groups spanning
multiple namespaces with a P1 incident and specialist handoffs. On PostgreSQL
sample data, the configured OpenRouter or OpenAI model can choose up to two
different checks across symptoms, record timing and runbook coverage. The next
decision uses the previous result. The model can request human review.

A case can use up to three supervisor calls. A batch admits up to two cases
for hosted planning in a 20-second window. If a decision fails, local rules
preserve completed checks and finish within the remaining check budget.
Set `OPSPILOT_SUPERVISOR=rules` on the worker and server for local coordination.
Specialist and assistant model settings remain separate.

## Human control

The supervisor has no write tools. The live lab uses local supervision and
retains its own bounded triage planner. Only `k8s-admin-agent` can apply the
exact checkout image change after local human approval. A failed or uncertain
recovery stays open for review. Only fresh verification establishes recovery.
