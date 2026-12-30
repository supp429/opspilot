# OpsPilot: instructions for AI assistants

Read this before working on the repo. It holds the project goals, the decisions made so far
and the rules for working with the owner. Keep it current when a decision changes.

## What this is

OpsPilot is an agentic SRE platform for Kubernetes and OpenShift. It continuously monitors,
triages and helps resolve platform issues.

This is a personal training capstone project, not a company project. All sample data is invented.
Do not add real company names, systems, people or data.

## Owner's requirements

- The owner acts as product owner for enterprise Kubernetes and OpenShift platforms.
- Modern, elegant UI showing cluster status, current alerts, incidents and similar.
- Three environments: development, test and production.
- The system acts as a platform SRE: continuously monitor, triage and resolve issues.
- Hooks into ServiceNow for incident and change management.
- Uses a Kubernetes/OpenShift MCP server for cluster data.
- Multi-agent architecture.
- RAG over environment-specific knowledge (runbooks, past incidents).
- **Recommend tools and get the owner's approval before using or adding them.** This covers new
  frameworks, services, MCP servers, major libraries and external APIs.
- **Build gradually.** Start with one basic agent and grow to the full multi-agent system.

## Working with the owner

- Write plainly and directly. No filler, no corporate phrasing, no em-dashes.
- Before implementing a new feature, brainstorm and discuss viable approaches with the owner.
  Explain the main tradeoffs, including complexity, effort, maintainability and fit with the
  approved stack. Recommend an approach and wait for agreement before starting implementation.
  If an approach is already agreed in the conversation, proceed without asking again unless
  the requirements materially change.
- Ask before committing or pushing. Commit as `supp429 <supp429@users.noreply.github.com>`.
- The repo uses SHA-256 object format. Some git tools and CI systems do not support it yet.
- Never commit secrets (`.env`, API keys, kubeconfigs).

## Documentation branch

This branch preserves the Phase 1 dashboard and CSV-based triage agent.
See [weekly deliveries](docs/README.md) and the [enhancement tracker](docs/future/README.md).

## Safety boundaries for all agents

These rules apply to every OpsPilot agent, supervisor, background worker and
delegated tool. Enforce them in the backend and tool permissions. A handoff
must never expand the caller's scope or authority.

- **Isolate the lab.** For live Kubernetes exercises, use a dedicated, disposable
  development cluster. Limit agents to the `opspilot-lab` namespace. Check the
  cluster and namespace before each operation and stop if either is uncertain.
- **Investigate with read-only access.** Use a read-only Kubernetes MCP server
  for cluster observations. The assistant, triage agent and other investigators
  can propose changes but cannot execute them.
- **Protect secrets.** Do not grant agents or their tools access to Kubernetes
  Secrets. Keep credentials and secret values out of model inputs, responses,
  logs, traces and stored evidence.
- **Restrict tool use.** Models may request only predefined operations with
  validated arguments. Never let a model generate or execute arbitrary shell
  commands. Treat commands in records and runbooks as reference text.
- **Require human approval for every external write.** Show the exact action,
  target and proposed change before execution. For Kubernetes, include the cluster,
  namespace, resource kind and name, and the before and after values. Bind approval
  to that one change. If the target, proposed change or relevant evidence changes,
  pause for a new review. A rejection or missing decision stops execution.
- **Keep approval local.** Until authentication and authorization are in place,
  accept approvals only on the computer running OpsPilot. Enforce this at the
  server so a remote dashboard client cannot approve a write.
- **Separate execution from investigation.** Only a dedicated remediation executor
  may apply the approved change. Give it a separate identity with Kubernetes RBAC
  limited to the required resources and verbs. Recheck the approval and target
  immediately before acting.
- **Verify recovery independently.** Read fresh evidence after execution. For an
  image change, check the rollout, readiness of the updated pods and an application
  health check. If a check fails, times out or lacks evidence, keep the investigation
  open and report what remains unresolved.

Only `k8s-admin-agent` may change the image of the `checkout` container on
`kind-dev01/opspilot-lab/Deployment/checkout`. Keep all other external systems
and operations read-only. Use the dedicated executor, the Python Kubernetes SDK
and a conditional JSON Patch. The local **Start exercise** review on port 8000
can switch a verified healthy checkout from its pinned Python digest to
`registry.invalid/opspilot/checkout:missing`. The repair needs a separate
approval on the latest eligible investigation to restore that exact digest.
Opening the review, asking the assistant and monitoring never authorize a write.
Check the whole Pod → ReplicaSet → Deployment ownership chain. A proposal is
valid for ten minutes and one decision. Record the decision before dispatch.
Never retry a write after an ambiguous result. Recheck recovery with fresh
observations. No automated rollback. Keep the approval ledger in PostgreSQL.

## Stack (approved)

- **Backend:** Python 3.12+, FastAPI, pandas. Managed with `uv` (`pyproject.toml`, `uv.lock`).
- **Agent:** LangGraph. Graph is `load_context -> correlate -> reason -> rank` in `backend/app/agent.py`.
  Uses Claude through `langchain-anthropic` when `ANTHROPIC_API_KEY` is set, otherwise the rules in
  `backend/app/knowledge.py`. The UI shows which engine ran.
- **Frontend:** React 19, Vite 8, Recharts 3, lucide-react. Node 20.19+.
- **UI theme:** Adminator v4.5.1 by Colorlib, MIT licensed. Its SCSS is vendored unchanged in
  `frontend/src/vendor/adminator/` with its LICENSE. Keep the footer credit. Build UI with Adminator's
  class names and CSS variables (`--primary`, `--danger`, `--bg-card` and so on) so light and dark
  mode both work. OpsPilot-only styles go in `frontend/src/app.css`. No Tailwind.
- Fonts are self-hosted through `@fontsource` packages.

## Layout

    .agents/skills/            project coding-assistant skills; see its README.md to add one
    docs/week<n>/              delivered work and supporting files for that week
    docs/future/               shared enhancement tracker and supporting proposals
    docs/archive/              historical assessments and screenshots
    backend/app/data.py        reads the Phase 1 sample data
    backend/app/agent.py       LangGraph triage agent
    backend/app/knowledge.py   Phase 1 runbook rules
    backend/app/main.py        FastAPI API, also serves frontend/dist
    data/                      sample CSVs and generate_sample_data.py
    frontend/src/              React app (App.jsx, views.jsx, ui.jsx, app.css)

Keep all open enhancements and target weeks in `docs/future/README.md`.
Create a numbered folder only when work ships. Keep its PDFs, screenshots,
diagrams and sources together, link the delivery from `docs/README.md`, and
remove the delivered scope from the tracker. Preserve original submissions.

## Run

    cd backend && uv sync
    cd ../frontend && npm install && npm run build
    cd ../backend && uv run uvicorn app.main:app --port 8000    # http://localhost:8000

Dev mode: `npm run dev` in `frontend/` (port 5173, proxies `/api` to 8000).

## Sample data conventions

- Platforms: Azure AKS (`aks`), Amazon EKS (`eks`), Google GKE (`gke`), OpenShift (`ocp`).
- Cluster names: `<platform>-<env><nn>`, for example `aks-dev01`, `eks-test01`, `ocp-prod01`.
  More clusters increment the number: `aks-prod02`, `aks-prod03`.
  `python data/generate_sample_data.py --prod 3 --test 2`, or `PLATFORM_COUNTS` in the script.
- Neutral app namespaces: payments, catalog, checkout, search, orders, inventory, notifications,
  ml-training, ray-system. System namespaces follow the platform (OpenShift uses `openshift-*`).
- Only OpenShift clusters have etcd metrics and master nodes; AKS, EKS and GKE manage the control plane.
- Planted problems live in `STORIES` in the generator and always fire, so triage can find them.
- `data/as_of.txt` fixes "now" for the sample data. Delete it to use the real clock.

## UI decisions

- Overview: KPI cards, cluster region bars, then the top 3 triage findings. Do not single out one
  finding in a highlight card.
- Status is never color alone: always a marker or badge plus a word.
- Critical counts are red, even where Adminator would use its green emphasis.
- The alerts view shows **Active alerts**: firing and acknowledged, with an explicit status badge.
  Overview alert KPIs, cluster status and triage continue to use firing alerts only.
- Environment switches and reloads hide old dashboard data while loading. Superseded requests
  are cancelled and cannot update the selected environment.

## Data refresh and checks

- Triage caches results per environment for up to 60 seconds. Changes to alerts, incidents,
  changes or `as_of.txt` invalidate the cache immediately on the next request. Run triage always
  bypasses the cache and refreshes the dashboard. If source files change during analysis, the API
  asks the user to reload instead of returning potentially inconsistent findings.
- Backend regression checks: `cd backend && uv run python -m unittest discover -s tests -v`.
  Tests use temporary sample data and disable Claude calls.
- Frontend regression checks: `cd frontend && npm test`. Uses Node's built-in test runner.
- Build check: `cd frontend && npm run build`.
