# Proposed ingestion pipeline with the Knowledge Agent

[Enhancement tracker](README.md) · [Current LangChain pipeline](../week2/rag_database_architecture.md#ingestion-pipeline-design)

After an incident is resolved, a Knowledge Agent could use LangGraph to draft
or update a runbook and pause for human review. Once a reviewer approves the
draft, the agent would call the existing LangChain pipeline.

```mermaid
flowchart TD
    I["Incident resolved"] --> L["Extract the confirmed cause, fix and recovery checks"]
    L --> S["Search reviewed knowledge"]
    S --> E{"Relevant runbook found?"}
    E -->|Yes| U["Draft an update to the existing runbook"]
    E -->|No| N["Draft a new runbook"]
    U --> H["Human review"]
    N --> H
    H --> A{"Approved?"}
    A -->|No| R["Revise the draft using reviewer feedback"]
    R --> H
    A -->|Yes| P["Add the approved version to the reviewed corpus"]
    P --> C["Run the existing LangChain ingestion pipeline"]
    C -->|On success| K["PostgreSQL · updated knowledge available for retrieval"]
```

For example, if an investigation confirmed that a credential rotation caused
an image pull failure, the agent could propose a new check in the registry
authentication runbook. Until the reviewer approves the change and indexing
succeeds, both agents would keep using the previously reviewed version.
