# Week 2 RAG database architecture

The indexing command prepares reviewed knowledge for search. When an engineer
asks a question, OpsPilot searches the indexed passages. Both steps use the same
`knowledge_chunks` table in PostgreSQL 18, running in one local Docker container.

Week 2 uses LangChain to index reviewed documents. The assistant and triage
agents use LangGraph to investigate issues and [retrieve guidance](#how-the-agents-retrieve-knowledge).

## Ingestion pipeline design

Run `uv run python -m app.rag` from `backend/` to index the [reviewed corpus](https://github.com/supp429/opspilot/tree/main/knowledge).
The Week 2 sample contains three runbooks and three resolved incident notes.
The indexer skips drafts and operational triage history.

```mermaid
flowchart TD
    R["Reviewed runbooks"] --> P["Validate Markdown and scope"]
    I["Reviewed notes from resolved incidents"] --> P
    P --> C["Split documents into passages by section"]
    C --> M["Attach source, section, platform and environment"]
    subgraph TX["One PostgreSQL transaction"]
        S["Sync passages with the LangChain indexing API"]
        V{"Embeddings enabled?"}
        E["Generate missing or outdated embeddings"]
        K["Commit changes to knowledge_chunks"]
        S --> V
        V -->|Yes| E
        E --> K
        V -->|No| K
    end
    M --> S
    K --> B["pg_textsearch · BM25 on search_text"]
    K -->|When vectors are available| D["pgvector · 1,536 dimensions per embedding"]
    B --> A["Ready for retrieval"]
    D --> A
```

A full first import produces **6 documents, 10 passages and 10 embeddings**.
The [indexer](https://github.com/supp429/opspilot/blob/main/backend/app/rag/ingestion.py)
removes obsolete passages and reuses vectors that match the text and embedding
model. By default, `text-embedding-3-small` generates a 1,536-dimensional vector
for each passage that needs one.

With `--keywords-only` or no embedding provider, OpsPilot skips new embeddings.
If an embedding call fails, PostgreSQL rolls back the update and the previous
index stays available.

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
