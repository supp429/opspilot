# OpsPilot project analysis: agent and assistant

Week 2 snapshot of the backend on `main` at commit
[`15e00ad`](https://github.com/supp429/opspilot/commit/15e00ad1e98b0b290ed90313b723a22992b06f6739f73481464e1d3ee87e0987).
Source links below refer to that version of the code.

**`agent.py` produces triage findings. `assistant.py` answers questions using operational
data and those findings.** They serve different parts of OpsPilot and run in the same
Python backend.

## The Python files in `backend/app`

| File | Purpose |
| --- | --- |
| [`main.py`][main] | Runs the FastAPI application, exposes API endpoints, calculates dashboard summaries, caches triage results and serves the frontend. |
| [`data.py`][data] | Reads the CSV files, filters by environment and handles timestamps. This is the data boundary intended for future live integrations. |
| [`agent.py`][agent] | Investigates related alerts and produces prioritized findings with likely causes and recommended steps. |
| [`knowledge.py`][knowledge] | Contains predefined troubleshooting playbooks, such as etcd latency, node failures and image-pull problems. |
| [`assistant.py`][assistant] | Handles chat questions, selects relevant records and returns an answer with sources. |
| [`__init__.py`][init] | Marks `app` as a Python package. It is currently empty. |

## The triage agent

The triage agent's job is to identify what needs investigation. Its LangGraph workflow is:

```text
load_context -> correlate -> reason -> rank
```

1. **Load context:** read firing alerts, open incidents and changes for the requested environment.
2. **Correlate:** group alerts from the same cluster that occurred close together.
3. **Reason:** attach related incidents and recent changes, then describe the likely cause,
   impact and next steps.
4. **Rank:** prioritize findings using alert severity, incident priority and environment.

For example, several etcd and API-related alerts could produce one finding:
*"etcd storage latency degrading the control plane."* These findings populate the Triage
page and the "Needs immediate attention" card.

When `ANTHROPIC_API_KEY` is configured, Claude can generate the explanations. Without a
configured key, or if the model call fails, the agent uses the rules and playbooks in
`knowledge.py`. It recommends investigation steps but does not execute them.

## The chat assistant

The assistant's job is to help users explore the information conversationally. Its smaller
LangGraph workflow is:

```text
select_context -> respond
```

For a question such as *"Show related incidents for ocp-prod01,"* it identifies the topic
and cluster, selects matching records and constructs a sourced answer. It also uses
conversation history to carry scope into follow-up questions.

Currently, topic selection uses keyword rules. Claude can write the response when
configured; otherwise, the assistant formats the matching data directly. If the model
call fails, the same data-based fallback remains available.

## How they work together

The connection between the workflows happens in `main.py`:

```mermaid
flowchart LR
    Q["Your chat question"] --> M["main.py"]
    D["data.py: operational records"] --> M
    T["agent.py: triage findings"] --> C["Triage cache"]
    C --> M
    M --> A["assistant.py"]
    A --> R["Answer with sources"]
```

A chat request receives a snapshot containing operational records and triage findings.
`main.py` reuses cached findings when valid, or runs the triage agent when they need
refreshing. The cache lasts up to 60 seconds per environment, with source-data changes
invalidating it on the next request.

The assistant does not independently invoke the triage agent as a tool. The API prepares
the snapshot and passes it into the assistant's workflow.

## Current behavior and future direction

Both workflows are **read-only** and run in response to requests. They support optional
Claude responses with deterministic fallbacks. Operational records currently come from
sample CSV files.

Continuous monitoring and a supervisor coordinating specialist agents are future steps.
Planned development includes live Kubernetes/OpenShift data through an MCP server, RAG
over runbooks and past incidents, and ServiceNow integration. `knowledge.py` supplies
static playbooks today; RAG is intended to replace that knowledge source.

Any future remediation or ServiceNow write requires a human approval step. The current
agent and assistant provide analysis and recommendations only.

[main]: https://github.com/supp429/opspilot/blob/15e00ad1e98b0b290ed90313b723a22992b06f6739f73481464e1d3ee87e0987/backend/app/main.py
[data]: https://github.com/supp429/opspilot/blob/15e00ad1e98b0b290ed90313b723a22992b06f6739f73481464e1d3ee87e0987/backend/app/data.py
[agent]: https://github.com/supp429/opspilot/blob/15e00ad1e98b0b290ed90313b723a22992b06f6739f73481464e1d3ee87e0987/backend/app/agent.py
[knowledge]: https://github.com/supp429/opspilot/blob/15e00ad1e98b0b290ed90313b723a22992b06f6739f73481464e1d3ee87e0987/backend/app/knowledge.py
[assistant]: https://github.com/supp429/opspilot/blob/15e00ad1e98b0b290ed90313b723a22992b06f6739f73481464e1d3ee87e0987/backend/app/assistant.py
[init]: https://github.com/supp429/opspilot/blob/15e00ad1e98b0b290ed90313b723a22992b06f6739f73481464e1d3ee87e0987/backend/app/__init__.py
