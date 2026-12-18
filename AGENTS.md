# OpsPilot: instructions for AI assistants

Read this before working on the repo. It holds the project goals, the decisions made so far
and the rules for working with the owner. Keep it current when a decision changes.

## What this is

OpsPilot is an agentic SRE platform for Kubernetes and OpenShift. It continuously monitors,
triages and helps resolve platform issues.

This is a personal training capstone project, not a company project. Operational sample data is
invented. CVE advisory metadata comes from the public Kubernetes official CVE feed; its cluster
assignments and triage statuses are simulated. Do not add real company systems, people or private data.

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

## Roadmap

1. **Done:** a read-only triage agent reading CSV files, plus the dashboard and scoped chat assistant.
2. Live data from a Kubernetes/OpenShift MCP server, read-only.
3. RAG over runbooks and past incidents (replaces `backend/app/knowledge.py`).
4. ServiceNow integration for incidents and changes. Any write needs human approval first.
5. More agents (remediation, change risk, capacity) under a supervisor.
6. A CVE agent to refresh the official Kubernetes feed and assess applicability against inventory.
   The current CVE card uses a saved public feed selection with simulated cluster matches.

The agent stays read-only until a phase explicitly adds writes with an approval step.

## Week 2 RAG design

- Use hosted GPT for the training demo. Production should also use a hosted model service,
  such as Azure OpenAI. The production knowledge database and retrieval software must be
  open source and support self-hosting without a vendor subscription.
- For the sample investigation, use a five-minute freshness window for dependency observations.
  At the start of triage, recheck a dependency if its last successful verification predates the
  failure or is older than five minutes. Reuse the observation for follow-ups within that window
  unless a relevant change or conflicting evidence calls it into question.
- If verification fails, label the observation as last known and show its verification time.
  Keep earlier observations with the investigation so later answers can cite what was known then.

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
    backend/app/data.py        only place that reads data; swap for MCP/ServiceNow later
    backend/app/agent.py       LangGraph triage agent
    backend/app/assistant.py   read-only chat over scoped dashboard evidence
    backend/app/knowledge.py   runbook rules (RAG later)
    backend/app/main.py        FastAPI API, also serves frontend/dist
    data/                      sample CSVs and generate_sample_data.py
    frontend/src/              React app (App.jsx, views.jsx, ui.jsx, app.css)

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
- `data/cve_feed_snapshot.json` is a selected snapshot of the Kubernetes official CVE feed.
  `vulnerabilities.csv` adds simulated cluster assignments and triage states. Regeneration is offline.
  Preserve source links, published dates, severity and the feed timestamp. Never describe a sample
  match as confirmed exposure. The public feed timestamp is separate from the operational sample clock.

## UI decisions

- Brand: a simplified blue compass, a 21px Inter Tight OpsPilot wordmark with Pilot in the primary
  accent, and the subtitle "Agentic SRE". The sidebar and compact mobile brand link to Overview.
  Use the same SVG mark for the favicon and theme-aware UI icon; keep brand styles in app.css.
- Overview is fleet-wide. Keep a cluster health total with healthy/unhealthy graphic, an incident
  card listing incidents by priority, and one immediate-attention card with manual previous/next arrows.
  Unhealthy means critical or degraded. No separate firing-alert or not-ready-node KPI cards.
- Show a cluster table with firing alerts, not-ready nodes and degraded operators. Its Prod/Test/Dev
  selector defaults to Prod and filters only its rows. The immediate-attention card has an independent
  All/Prod/Test/Dev selector defaulting to All. There is no topbar environment selector.
- Both card filters use already loaded data without API calls, page loading states or scroll resets.
  Cluster totals, incidents (P1/P2/P3 order) and CVEs always cover all environments. Show real CVEs
  with clearly simulated applicability and triage states, plus links to the official advisories.
- Keep Overview alongside a dedicated Assistant page with an Overview question launcher and contextual
  Ask actions. Chat is read-only, scoped by environment/cluster, with source links and data timestamps.
  Changing an assistant cluster scope clears chat and cancels old requests; card filters do not affect
  chat. Claude is optional; offline replies use data lookup. General chat starts across all environments.
- Status is never color alone: always a marker or badge plus a word.
- Critical counts are red, even where Adminator would use its green emphasis.
- The alerts view shows **Active alerts**: firing and acknowledged, with an explicit status badge.
  Overview alert KPIs, cluster status and triage continue to use firing alerts only.
- Explicit dashboard reloads hide old data while loading. Superseded requests are cancelled and
  cannot update the dashboard. Local card filters do not reload dashboard data.

## Data refresh and checks

- Triage caches results per environment for up to 60 seconds. Changes to alerts, incidents,
  changes or `as_of.txt` invalidate the cache immediately on the next request. Run triage always
  bypasses the cache and refreshes the dashboard. If source files change during analysis, the API
  asks the user to reload instead of returning potentially inconsistent findings.
- Backend regression checks: `cd backend && uv run python -m unittest discover -s tests -v`.
  Tests use temporary sample data and disable Claude calls.
- Frontend regression checks: `cd frontend && npm test`. Uses Node's built-in test runner.
- Build check: `cd frontend && npm run build`.
