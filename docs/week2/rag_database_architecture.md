# Week 2 RAG database architecture

The indexing command prepares reviewed knowledge for search. When an engineer
asks a question, OpsPilot searches the indexed passages. Both steps use the same
`knowledge_chunks` table in PostgreSQL 18, running in one local Docker container.

**Week 2 uses LangChain for ingestion and LangGraph for the assistant and triage
agents.** The [proposed LangGraph ingestion workflow](#proposed-langgraph-ingestion-workflow)
shows how the same indexing steps could run under LangGraph.

## How knowledge enters PostgreSQL

Run `uv run python -m app.rag` from `backend/` to index the [reviewed corpus](https://github.com/supp429/opspilot/tree/main/knowledge).
The Week 2 sample contains three runbooks and three resolved incident notes.
LangChain splits them into ten passages. Drafts and operational triage history
stay out of the corpus.

```mermaid
flowchart TD
    R["Reviewed runbooks"] --> P["Validate Markdown and scope"]
    I["Resolved incident notes"] --> P
    P --> C["Split by section and attach citation metadata"]
    subgraph TX["One PostgreSQL transaction"]
        S["Sync passages with the LangChain indexing API"]
        V{"Generate embeddings?"}
        E["Generate missing or outdated embeddings"]
        K["Commit changes to knowledge_chunks"]
        S --> V
        V -->|Yes| E
        E --> K
        V -->|No| K
    end
    C --> S
    K --> B["pg_textsearch · BM25 on search_text"]
    K --> D["pgvector · 1,536 dimensions per embedding"]
```

Each passage keeps its filename, section, platform and environment. The
[indexer](https://github.com/supp429/opspilot/blob/main/backend/app/rag/ingestion.py)
removes obsolete passages and reuses vectors that match the text and embedding
model. By default, `text-embedding-3-small` generates a 1,536-dimensional vector
for each passage that needs one.

With `--keywords-only` or no embedding provider, OpsPilot skips new embeddings.
If an embedding call fails, PostgreSQL rolls back the update and the previous
index stays available.

## Proposed LangGraph ingestion workflow

A LangGraph `StateGraph` could coordinate the existing ingestion steps and tell
the operator whether the update succeeded. The graph would pass the prepared
passages, indexing mode and result between steps.

```mermaid
flowchart TD
    Start([START]) --> Prepare["Prepare passages with LangChain"]
    Prepare --> Valid{"Valid, nonempty corpus?"}
    Valid -->|No| Reject["Report input error"]
    Valid -->|Yes| Publish["Publish the index in one transaction"]
    Publish -->|Committed| Summary["Report index counts"]
    Publish -->|Rolled back| Failure["Report indexing error"]
    Reject --> Finish([END])
    Summary --> Finish
    Failure --> Finish
```

The publish node would own the entire transaction shown above. This keeps a
failed update from exposing new text alongside old vectors. A successful first
run with embeddings would report **6 documents, 10 passages and 10 embeddings**.

## How the agents retrieve knowledge

Both LangGraph agents use the same LangChain retriever. It filters by platform,
environment, alert and component before each search. The assistant can use up to
five passages. The triage agent keeps up to two runbook passages with its finding.

```mermaid
flowchart TD
    A["Assistant question and symptoms"] --> R["LangChain HybridRetriever"]
    T["Triage task and symptoms"] --> R
    subgraph PG["PostgreSQL 18 · knowledge_chunks"]
        B["pg_textsearch · keyword matches"]
        V["pgvector · similar meanings"]
    end
    R -->|Scoped text query| B
    R -->|Scoped query vector| V
    B --> F["Combine ranks with Reciprocal Rank Fusion"]
    V --> F
    F --> P["Assistant · up to five passages"]
    F --> S["Triage · save up to two runbook passages"]
    P --> G["GPT drafts the answer"]
    O["Current alerts, incidents and changes"] --> G
    G --> C["OpsPilot checks the citations"]
    C --> H["Cited answer in the assistant"]
```

If vector search is unavailable, the retriever uses BM25 alone. If GPT is
unavailable or its citations fail validation, the assistant can quote the
retrieved passages directly.

## Example investigation

In the [guided investigation](submission.md), four `ImagePullBackOff` alerts on
`aks-dev01` report `registry pull unauthorized`. BM25 can match those words in
the [registry authentication runbook](https://github.com/supp429/opspilot/blob/main/knowledge/runbooks/kubernetes/image-pull.md#diagnosis-registry-authentication).
Semantic search can also surface [CASE-101](https://github.com/supp429/opspilot/blob/main/knowledge/resolved_incidents/case-registry.md),
where a credential rotation disrupted image pulls. That case suggests checking
pull permissions. The current incident still needs independent confirmation.
