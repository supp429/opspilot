# OpsPilot, Phase 1

A read-only triage agent (LangGraph), an operations dashboard and a scoped chat assistant, fed by CSV files.

## Run

Needs [uv](https://docs.astral.sh/uv/) and Node 20.19+ (Vite 8).

    cd backend && uv sync                           # creates .venv from uv.lock
    uv run python ../data/generate_sample_data.py   # optional, regenerates sample CSVs
    cd ../frontend && npm install && npm run build
    cd ../backend && uv run uvicorn app.main:app --port 8000   # open http://localhost:8000

Add a package with `uv add <name>`. Commit both `pyproject.toml` and `uv.lock`.

Dev mode with hot reload: `npm run dev` in `frontend/` (port 5173, proxies /api to 8000).

Set `ANTHROPIC_API_KEY` to have Claude write triage findings and assistant replies. Without it, triage
uses the rules in `backend/app/knowledge.py` and chat uses deterministic data lookups. The UI shows
which engine ran. Assistant provider failures fall back to data lookup.

## Layout

- `.agents/skills/`: project coding-assistant workflows. See the [skills guide](.agents/skills/README.md) to add one.
- `data/`: operational CSVs, `vulnerabilities.csv`, a public CVE feed snapshot and `as_of.txt` (the "now" for operational sample data)
- `backend/app/data.py`: the only place that reads CSVs. Swap it for MCP and ServiceNow calls later.
- `backend/app/agent.py`: load_context, correlate, reason, rank
- `backend/app/assistant.py`: select_context, respond; read-only chat over scoped dashboard evidence
- `backend/app/knowledge.py`: runbook rules now, RAG in phase 3
- `frontend/src`: React, Vite, Adminator, Recharts

## Sample data

The generator builds clusters on Azure AKS, Amazon EKS, Google GKE and OpenShift, named `<platform>-<env><nn>`:
`aks-dev01`, `eks-test01`, `gke-prod01`, `ocp-prod01` and so on. Default is one cluster per platform per environment.
For more, the number at the end goes up:

    uv run python ../data/generate_sample_data.py --prod 3 --test 2   # aks-prod01..03, aks-test01..02, ...

Per-platform counts can be set in `PLATFORM_COUNTS` at the top of the script.

## Overview and assistant

Overview shows the whole fleet. The cluster graphic shows healthy and unhealthy totals (critical and
degraded count as unhealthy). A cluster table includes firing alerts, nodes not ready and degraded
operators; its **Prod/Test/Dev** selector defaults to **Prod** and filters only the table. The
immediate-attention card has its own **All/Prod/Test/Dev** filter, defaulting to **All**, plus manual
previous/next controls. Both filters update locally without reloading the page or resetting other cards.
Cluster totals, open incidents and CVEs remain fleet-wide. Incidents are ordered P1, P2, P3 and so on.
There is no environment selector in the topbar.

Use **Ask OpsPilot** or a contextual **Ask** action to open the Assistant. It supports cluster health,
active alerts, related incidents, changes, triage recommendations and CVE review. Replies include record
sources, scope, data timestamp and the engine used. General questions start across all environments;
contextual Ask actions narrow to a cluster. Follow-ups retain scope, including an environment requested
in fleet-wide chat. Choosing a cluster or starting a new conversation clears the previous conversation
and cancels pending requests. Overview card filters do not affect chat. Chat remains in memory when
navigating between views and resets on browser reload. No cluster or ServiceNow writes are performed.

## CVE samples

`data/cve_feed_snapshot.json` contains three real advisories selected from the
[official Kubernetes CVE feed](https://kubernetes.io/docs/reference/issues-security/official-cve-feed/),
with IDs, severities, publication dates, source URLs and the feed update timestamp. It is a saved
selection, not a complete or live vulnerability feed. The generator uses it offline to produce
`vulnerabilities.csv` with **simulated cluster assignments and triage statuses**. These assignments
are not version matches or confirmed exposure, including for provider-managed clusters. Component
inventory, configuration and provider advisories must be checked to establish applicability.

The public feed timestamp is independent of the operational sample clock. `GET /api/vulnerabilities`
accepts the same environment filter as the dashboard; the data is also included in `/api/overview`.
`POST /api/assistant` accepts `env`, optional `cluster_id`, `message` and up to 10 history messages.
A future agent will refresh public advisories from the internet and assess cluster applicability.

## Refreshing sample data

Keep the column names when updating the invented sample CSVs, then click Reload CSVs. Changed triage
inputs automatically invalidate cached findings. Unchanged results are reused for up to 60 seconds;
Run triage always performs a fresh analysis and reloads the dashboard. Delete `as_of.txt` to use the
current clock. If files change during analysis, reload again after the update finishes.

The Active alerts view includes firing and acknowledged alerts, with a status badge on each row.
Cluster status and triage use firing alerts only. The Overview card environment filters use the already
loaded fleet snapshot and require no additional requests.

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
6. CVE feed updates and inventory-based applicability assessment
