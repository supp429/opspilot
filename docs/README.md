# OpsPilot weekly documentation

Project briefs, screenshots and supporting source files are maintained on the `docs` branch.
Each week's material belongs in a numbered folder: `week1`, `week2`, and so on.

## Week 1

The Phase 1 overview and the owner's approach to vibe coding:

- [Complete brief with approach (3 pages)](week1/OpsPilot-overview-and-approach.pdf)
- [Project overview (2 pages)](week1/OpsPilot-overview.pdf)
- [Vibe coding approach (1 page)](week1/OpsPilot-vibe-coding-approach.pdf)
- [Source files and regeneration instructions](week1/README.md)

## Week 2

### How OpsPilot uses RAG

**[One-page PDF](week2/OpsPilot-Week-2-Corpus-and-RAG.pdf)** · [Markdown](week2/corpus_and_rag.md) · [Guided investigation](week2/submission.md)

Four sample workloads on `aks-dev01` report `ImagePullBackOff` with the same error,
`registry pull unauthorized`. The walkthrough shows how the assistant uses that evidence
to recommend registry access checks and how to verify each citation.

The [reviewed corpus](https://github.com/supp429/opspilot/tree/main/knowledge) pairs three
runbooks with three simulated incidents covering registry access, missing image tags and
OpenShift operator failures. LangChain splits the documents into ten passages. OpsPilot
filters them by platform and environment, then combines BM25 keyword search with
pgvector similarity search in PostgreSQL.

### Implementation and design

- [OpsPilot overview and local setup](https://github.com/supp429/opspilot/blob/main/README.md)
- [RAG database architecture, ingestion and hybrid search](week2/rag_database_architecture.md)
- [Chunking, indexing and retrieval code](https://github.com/supp429/opspilot/tree/main/backend/app/rag)
- [Overview refactoring and assistant integration](week2/overview_and_assistant_summary.md)
- [How the assistant and triage agent work together](week2/project_analysis.md)

### Archive

- [Frontend assessment and screenshots before the redesign](week2/archive/frontend_assessment.md)

## Week 4

### Action items

- [ ] Add agent evaluations (evals) for the OpsPilot assistant and triage agent.

## Future work

- [OpsPilot future work mind map](future/OpsPilot-future-work-mindmap.pdf)
- [Deep Agents framework usage](future/deep_agents_framework_usage.md)
  covers the proposed investigation supervisor, human-approved remediation and Week 4 evaluations.
- [Graph RAG for dependency tracing and impact analysis](future/graph_rag.md)
  explores how a future triage agent could connect alerts to shared dependencies and recent changes.

### Design discussions

- [ ] **Decision models.** Evaluate whether a decision model such as Jev could help OpsPilot
  choose the next triage step. Compare its choices with the current rules on the same sample
  alerts, including when to gather more evidence or escalate to an operator.
- [ ] **Short-term memory.** Test whether recent chat history is enough for follow-up questions
  and agent handoffs. If additional memory helps, decide what to retain per investigation,
  when it expires and what to clear when the operator switches clusters or environments.
- [ ] **Observability, logging and tracing.** Explore how to link the assistant's answer traces
  with structured logs and metrics across agent handoffs, retrieval, model calls and background
  triage. Decide how to trace one investigation end to end, spot slow or failed steps and keep
  sensitive data out of logs.

## Adding the next week

Use `docs/week3/` for next week's documents. Add its links to this index when the files are ready.
Continue with `docs/week4/`, `docs/week5/`, and so on for later weeks.

Keep each week's PDFs, screenshots, diagrams and editable sources together. Preserve previous
weeks as snapshots of the project's progress.
