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

The Overview redesign, assistant integration and Python backend:

- [Overview refactoring and assistant integration](week2/overview_and_assistant_summary.md)
- [Project analysis: agent and assistant](week2/project_analysis.md)
- [OpsPilot future work mind map](week2/OpsPilot-future-work-mindmap.pdf)

### Action items

- [ ] Discuss and create starter runbooks for Kubernetes and OpenShift to seed the Week 2 RAG knowledge base.
  Consider `ImagePullBackOff` on Kubernetes and a degraded cluster operator on OpenShift. For each topic we
  choose, document the symptoms, diagnostic checks, and evidence an operator should collect to confirm recovery.

## Adding the next week

Use `docs/week3/` for next week's documents. Add its links to this index when the files are ready.
Continue with `docs/week4/`, `docs/week5/`, and so on for later weeks.

Keep each week's PDFs, screenshots, diagrams and editable sources together. Preserve previous
weeks as snapshots of the project's progress.
