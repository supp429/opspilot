# Week 2 delivery

[All weeks](../README.md) · [OpsPilot overview and local setup](https://github.com/supp429/opspilot/blob/main/README.md)

## How OpsPilot uses RAG

**[One-page PDF](OpsPilot-Week-2-Corpus-and-RAG.pdf)** · [Markdown](corpus_and_rag.md) · [Guided investigation](submission.md)

Four sample workloads on `aks-dev01` report `ImagePullBackOff` with the same error,
`registry pull unauthorized`. The walkthrough shows how the assistant uses that evidence
to recommend registry access checks and how to verify each citation.

The [reviewed corpus](https://github.com/supp429/opspilot/tree/main/knowledge) pairs three
runbooks with three simulated incidents covering registry access, missing image tags and
OpenShift operator failures. LangChain splits the documents into ten passages. OpsPilot
filters them by platform and environment, then combines BM25 keyword search with
pgvector similarity search in PostgreSQL.

## Implementation

- [LangChain ingestion and PostgreSQL indexing](rag_database_architecture.md#ingestion-pipeline-design)
- [Hybrid search and cited answers](rag_database_architecture.md#how-the-agents-retrieve-knowledge)
- [Chunking, indexing and retrieval code](https://github.com/supp429/opspilot/tree/main/backend/app/rag)
- [Dashboard screenshot](dashboard-dev.png)
- [Overview redesign and assistant integration](overview_and_assistant_summary.md)
- [Assistant and triage agent at the first Week 2 integration](project_analysis.md)
