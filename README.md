# OpsPilot, Phase 1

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

- `data/`: clusters, nodes, alerts, incidents, changes CSVs, plus `as_of.txt` (the "now" for sample data)
- `backend/app/data.py`: the only place that reads CSVs. Swap it for MCP and ServiceNow calls later.
- `backend/app/agent.py`: load_context, correlate, reason, rank
- `backend/app/knowledge.py`: runbook rules now, RAG in phase 3
- `frontend/src`: React, Vite, Tailwind, Recharts

## Using your real exports

Keep the column names in the sample CSVs, replace the files, click Reload CSVs. Delete `as_of.txt` to use the current clock.

## Roadmap

1. Triage agent on CSV (this)
2. Live data through the Kubernetes/OpenShift MCP server, read-only
3. RAG over company runbooks and past incidents
4. ServiceNow incident and change integration, with approval before any write
5. More agents (remediation, change-risk, capacity) with a supervisor
