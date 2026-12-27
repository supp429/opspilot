# Week 2 RAG database architecture

The Week 2 design uses one local PostgreSQL 18 container for both search methods.
`pgvector` finds passages with similar meaning. `pg_textsearch` ranks keyword matches
using BM25. Both search the same collection of sample runbooks and resolved incident notes.

```mermaid
flowchart TD
    A[OpsPilot LangGraph] --> B[Hybrid Retriever]

    subgraph Docker[Local Docker Container]
        subgraph PG[PostgreSQL 18]
            C[Knowledge Documents]
            D[Document Chunks]
            E[pgvector]
            F[pg_textsearch]
            C --> D
            D --> E
            D --> F
        end
    end

    B --> E
    B --> F
    E --> G[Reciprocal Rank Fusion]
    F --> G
    G --> H[GPT]
    H --> I[Cited Answer]
```

Each chunk keeps its source document, section, platform and environment. During triage,
OpsPilot searches the passages that apply to the affected cluster. Reciprocal Rank Fusion
combines the two result lists using each passage's position in each list. Hosted GPT
receives the highest-ranked passages and the current operational evidence so the operator
can check the answer against its sources.

## Example investigation

For `ImagePullBackOff` on `aks-dev01`, BM25 can find a runbook section containing
`ImagePullBackOff` and `unauthorized`. Semantic search can also find a resolved incident
described as “pods stopped downloading images after a credential rotation.” The answer
can cite both passages to explain why checking registry access is a useful first step.
The operator still needs evidence from this incident to confirm the cause.
