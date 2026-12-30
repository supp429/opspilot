# OpsPilot documentation

[Project overview](https://github.com/supp429/opspilot/blob/main/README.md) · [Future enhancements](future/README.md) · [Archive](#archive)

Weekly folders contain the work delivered that week, including the original
submission files, screenshots and supporting notes.

## Week 1

The first dashboard groups sample alerts into ranked investigations. The project
brief shows the dashboard, the triage workflow and the approach to building OpsPilot.

- [Complete brief with development approach](week1/OpsPilot-overview-and-approach.pdf)
- [Project overview](week1/OpsPilot-overview.pdf) · [Vibe coding approach](week1/OpsPilot-vibe-coding-approach.pdf)
- [Dashboard screenshot](week1/screenshots/overview.png) · [Triage screenshot](week1/screenshots/triage.png)
- [Week 1 files and regeneration instructions](week1/README.md)

## Week 2

The assistant uses current records, reviewed runbooks and past incidents to explain
an image pull failure. The walkthrough shows how to check its citations.

- [One-page RAG brief](week2/OpsPilot-Week-2-Corpus-and-RAG.pdf) · [Markdown](week2/corpus_and_rag.md)
- [Guided investigation](week2/submission.md) · [RAG architecture](week2/rag_database_architecture.md)
- [All Week 2 deliverables](week2/README.md)

## Week 3

[From alert to verified recovery · Two-page submission](week3/OpsPilot-Week-3-Agentic-System.pdf) · [Markdown](week3/submission.md)

[Investigation supervisor](week3/supervisor.md) covers centralized ownership,
selective Deep Agents coordination and the sample investigation walkthrough.

[Follow a live Kubernetes investigation](week3/k8s_agents.md) from the alert
detected by `k8s-monitoring-agent` to the checks, evidence and findings saved by
`k8s-triage-agent`. Review an exact image replacement before `k8s-admin-agent`
can apply it and verify recovery in the disposable lab. The [main dashboard
walkthrough](week3/k8s_agents.md#repeat-the-exercise-from-the-main-dashboard)
explains how to start another exercise with a separate approval.

## Future enhancements

Use the [enhancement tracker](future/README.md) for all open work, including
proposals, design decisions and target weeks. Links in the table lead to the
supporting designs.

## Archive

- [Frontend assessment and screenshots before the redesign](archive/frontend_assessment.md)

## Adding a delivery

Create `docs/week<N>/` when the work ships. Add the delivered materials, link them
here and remove the completed scope from the tracker. Keep unfinished work in
the tracker even if it already has a target week.
