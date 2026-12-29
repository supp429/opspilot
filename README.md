# OpsPilot documentation

[OpsPilot overview](https://github.com/supp429/opspilot/blob/main/README.md) · [Local setup](https://github.com/supp429/opspilot/blob/main/README.md#local-development) · [Weekly documentation](docs/README.md)

## Week 2 submission

**Why are four workloads on `aks-dev01` failing to pull their images?**

The Week 2 investigation shows how OpsPilot uses retrieval-augmented generation (RAG)
to answer that question. The assistant compares current alerts with reviewed runbooks
and past incidents, then cites the passages behind its recommended checks.

1. **[Read the one-page brief](docs/week2/OpsPilot-Week-2-Corpus-and-RAG.pdf)** or [open the Markdown version](docs/week2/corpus_and_rag.md).
2. [Follow the investigation](docs/week2/submission.md) to reproduce the example and check the citations.
3. [Explore the architecture and supporting documents](docs/README.md#week-2).

Use the [main branch](https://github.com/supp429/opspilot/tree/main) to run the Week 2 investigation.
The application files on this branch preserve the Phase 1 snapshot.

<details>
<summary>Phase 1 setup and project notes</summary>

One read-only triage agent (LangGraph) plus a dashboard, fed by CSV files.

## Run

Needs [uv](https://docs.astral.sh/uv/) and Node 20.19+ (Vite 8).

    cd backend && uv sync                           # creates .venv from uv.lock
    uv run python ../data/generate_sample_data.py   # optional, regenerates sample CSVs
    cd ../frontend && npm install && npm run build
    cd ../backend && uv run uvicorn app.main:app --port 8000   # open http://localhost:8000

Add a package with `uv add <name>`. Commit both `pyproject.toml` and `uv.lock`.

Dev mode with hot reload: `npm run dev` in `frontend/` (port 5173, proxies /api to 8000).

Set `ANTHROPIC_API_KEY` to have Claude write the triage findings. Without it the agent uses the rules in `backend/app/knowledge.py`. The dashboard shows which engine ran.

## Layout

- `.agents/skills/`: project coding-assistant workflows. See the [skills guide](.agents/skills/README.md) to add one.
- [Week 1 documentation](docs/week1/README.md) includes the project brief, architecture diagram, screenshots and vibe coding approach.
- `data/`: clusters, nodes, alerts, incidents, changes CSVs, plus `as_of.txt` (the "now" for sample data)
- `backend/app/data.py`: the only place that reads CSVs. Swap it for MCP and ServiceNow calls later.
- `backend/app/agent.py`: load_context, correlate, reason, rank
- `backend/app/knowledge.py`: runbook rules now, RAG in phase 3
- `frontend/src`: React, Vite, Adminator, Recharts

## Sample data

The generator builds clusters on Azure AKS, Amazon EKS, Google GKE and OpenShift, named `<platform>-<env><nn>`:
`aks-dev01`, `eks-test01`, `gke-prod01`, `ocp-prod01` and so on. Default is one cluster per platform per environment.
For more, the number at the end goes up:

    uv run python ../data/generate_sample_data.py --prod 3 --test 2   # aks-prod01..03, aks-test01..02, ...

Per-platform counts can be set in `PLATFORM_COUNTS` at the top of the script.

## Refreshing sample data

Keep the column names when updating the invented sample CSVs, then click Reload CSVs. Changed triage
inputs automatically invalidate cached findings. Unchanged results are reused for up to 60 seconds;
Run triage always performs a fresh analysis and reloads the dashboard. Delete `as_of.txt` to use the
current clock. If files change during analysis, reload again after the update finishes.

The Active alerts view includes firing and acknowledged alerts, with a status badge on each row.
Overview alert KPIs, cluster status and triage use firing alerts only. Switching environments clears
the previous results while the new data loads.

## Checks

    cd backend && uv run python -m unittest discover -s tests -v
    cd ../frontend && npm test && npm run build

Backend tests use temporary sample files and disable Claude calls. Frontend tests use Node's
built-in runner to check request cancellation, late responses and error recovery.

## Roadmap

1. Triage agent on CSV (this)
2. Live data through the Kubernetes/OpenShift MCP server, read-only
3. RAG over environment-specific sample runbooks and past incidents
4. ServiceNow incident and change integration, with approval before any write
5. More agents (remediation, change-risk, capacity) with a supervisor

</details>
