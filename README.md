<p align="center">
  <img src="frontend/public/logo.svg" width="76" height="76" alt="">
</p>

<h1 align="center">OpsPilot</h1>

<p align="center">
  <strong>Agentic SRE Platform for Kubernetes and OpenShift</strong>
</p>

<p align="center">
  OpsPilot helps on-call engineers take a Kubernetes or OpenShift alert from
  the first sign of trouble to verified recovery. Its agents group related
  alerts, investigate the cause and bring the evidence, runbooks and proposed
  fix into one place. Engineers can question the findings in chat and decide
  whether to approve a change. In the Kubernetes lab, OpsPilot applies the
  approved fix and checks that the workload is healthy again.
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#local-development">Local development</a> ·
  <a href="#project-layout">Project layout</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

<p align="center">
  <em>“The Overview should tell me how healthy my infrastructure is, what OpsPilot is doing about it, and where it needs my help.”</em>
</p>

<p align="center">
  <a href="assets/opspilot-dashboard.png">
    <img src="assets/opspilot-dashboard.png" width="600" alt="OpsPilot Overview in dark mode with Ask OpsPilot, fleet health, investigation progress, items needing attention, agent activity, outcomes and knowledge">
  </a>
</p>

## Features

- **Fleet health.** See cluster health across production, test and development, track investigations in progress and open the decisions that need your attention.
- **Live Kubernetes monitoring.** The [Kubernetes MCP server](backend/lab/README.md) gives the monitoring agent access to pod status and events in an isolated cluster. A current image pull failure opens an alert even when the dashboard is closed.
- **Autonomous triage.** A supervisor groups related alerts, ranks investigations and assigns the triage agent. The agent chooses follow-up checks, cites the evidence and flags uncertainty for human review.
- **Contextual assistant.** Ask a question from Overview or press Ctrl+K (Cmd+K on Mac) in an investigation. Request fresh triage, compare assessments or ask why the supervisor requested human review.
- **Investigation history.** Follow one timeline from detection through recovery. Expand each entry to see who acted, the evidence they used and what changed. Earlier assessments keep their original sources.
- **[Human review](backend/lab/README.md#handle-needs-review).** Add context, request a specific check or escalate an investigation. Record false positives and verify manual repairs from the same timeline.
- **Human-in-the-loop remediation.** Review the exact image replacement for the lab’s checkout workload. A local approval authorizes one change. OpsPilot then checks the rollout, replacement pod and application health.
- **Alerts, incidents and CVEs.** Filter queues by environment, priority or status. Review possible cluster exposure against the official Kubernetes advisories. Current CVE matches use simulated inventory.
- **Agent activity.** Check the last successful scan, see which alerts have been investigated and review the checks each agent performed.
- **Knowledge and continuous self-learning.** Publish reviewed runbooks and incident resolutions to improve future investigations. The Knowledge dashboard shows indexing coverage, and citations open the exact passage behind a recommendation.

## Architecture

The React dashboard and assistant use FastAPI. Background scans and on-demand
requests reach the same [LangGraph supervisor](backend/README.md#investigation-supervisor).
It owns the investigation while the triage agent decides which evidence to check next.

<p align="center">
  <a href="assets/opspilot-architecture.png">
    <img src="assets/opspilot-architecture.svg" width="100%" alt="The dashboard assistant and Kubernetes MCP monitor feed a LangGraph supervisor. It assigns triage, optionally delegates sample checks through Deep Agents, and saves evidence in PostgreSQL. A local engineer approves the lab image change before the admin agent applies it and verifies recovery.">
  </a>
</p>

- **Live Kubernetes lab.** The monitoring agent reads pod status and events through the Model Context Protocol (MCP). Supervision runs locally. Only the admin agent can change the checkout image, using a separate Kubernetes identity and the Python SDK.
- **Sample fleet.** For complex cases, [LangChain Deep Agents](backend/app/agents/supervisor/planner.py) can delegate checks on symptoms, incident timing and runbook coverage. The supervisor falls back to local rules if the planner is unavailable.
- **Shared knowledge.** PostgreSQL separates live and sample records. Both workflows can search reviewed guidance through LangChain using BM25 keyword search and optional pgvector similarity search.

## Local development

Start with Docker Compose, [uv](https://docs.astral.sh/uv/), Python 3.12+ and Node.js
with npm (22.12+ or 20.x from 20.19 onward). The local setup uses the bundled dataset
and runs without an AI provider key. The optional [Kubernetes lab](backend/lab/README.md)
monitors live pod status and events through MCP. Add the lab to the
[main dashboard](backend/lab/README.md#use-the-combined-fleet) to review a
live alert, inspect the investigation, approve a repair and verify recovery.

### Configure the database

From the repository root, create a private `.env` file. If one already exists, add
`OPSPILOT_DB_PASSWORD` only if missing. Keep the same password for the lifetime of
the PostgreSQL volume.

```sh
(umask 077 && set -C && python3 -c 'import secrets; print("OPSPILOT_DB_PASSWORD=" + secrets.token_urlsafe(32))' > .env)
```

### Start OpsPilot

```sh
docker compose up -d --build --wait db
cd backend
uv sync --locked
uv run python -m app.ingest
uv run python -m app.rag --keywords-only
cd ../frontend
npm ci
npm run build
cd ../backend
uv run uvicorn app.main:app --port 8000 --reload
```

Open **[OpsPilot on localhost:8000](http://localhost:8000)**. FastAPI serves both the
dashboard and the API. The first build compiles the PostgreSQL search extensions.

<details>
<summary><strong>Enable GPT and hybrid search</strong></summary>

[Configure OpenRouter or OpenAI](backend/README.md#hosted-models), then run
`uv run python -m app.rag` from `backend/` to generate embeddings. Hybrid search
combines BM25 keyword matches with semantic similarity. GPT uses the retrieved
passages and operational evidence to draft cited answers.

Hosted requests can send questions and supporting records to the provider and incur
charges. Without a key, OpsPilot uses local triage rules and BM25 search.

</details>

<details>
<summary><strong>Run the frontend and background agent</strong></summary>

Keep FastAPI running and use a separate terminal for each process.

| Task | Directory | Command |
| --- | --- | --- |
| Start Vite with hot reload | `frontend/` | `npm run dev` |
| Investigate active alerts every 60 seconds | `backend/` | `uv run python -m app.monitor` |
| Run a single scan | `backend/` | `uv run python -m app.monitor --once` |

Vite serves [localhost:5173](http://localhost:5173) and proxies `/api` to port 8000.
To shut down, stop the processes with Ctrl+C and run `docker compose down` from
the repository root. The named volume retains records and investigation history.

</details>

<details>
<summary><strong>Run tests and build the frontend</strong></summary>

From the repository root, run the backend tests, frontend tests and production build.

```sh
(cd backend && uv run python -m unittest discover -s tests -v)
(cd frontend && npm test && npm run build)
```

To include PostgreSQL integration tests, use this backend command with the local
database running. The tests create and remove temporary schemas.

```sh
(cd backend && OPSPILOT_TEST_POSTGRES=1 uv run python -m unittest discover -s tests -v)
```

</details>

## Project layout

The React dashboard calls a FastAPI backend. In the live lab, `k8s-monitoring-agent`
detects failures and publishes alerts. Both the background worker and the assistant
ask the supervisor to assign `k8s-triage-agent`. Only `k8s-admin-agent` can apply
a reviewed image update. PostgreSQL keeps operational history separate from the reviewed
knowledge used for retrieval-augmented generation (RAG).

| Component | Location |
| --- | --- |
| Dashboard and chat | [React views, components and API client](frontend/src/) |
| Application server | [FastAPI entry point](backend/app/main.py), [API routes](backend/app/api/) and [operational queries](backend/app/tools/) |
| Agents | [Investigation supervisor](backend/app/agents/supervisor/), [Assistant](backend/app/agents/assistant/), [k8s-monitoring-agent](backend/app/agents/k8s_monitoring_agent/), [k8s-triage-agent](backend/app/agents/k8s_triage_agent/), [k8s-admin-agent](backend/app/agents/k8s_admin_agent/) and [background worker](backend/app/workers/monitor.py) |
| Knowledge retrieval | [Runbooks and resolved incidents](knowledge/) and [LangChain indexing and retrieval](backend/app/rag/) |
| Model services | [Providers and embeddings](backend/app/llm/) and [usage and answer traces](backend/app/observability/) |
| Data and history | [Local dataset](data/) and [record storage and SQL](backend/app/storage/) |
| Infrastructure | [Docker Compose](compose.yaml) and [PostgreSQL with pgvector and pg_textsearch](database/) |
| Tests | [Backend test suites](backend/tests/) and frontend tests alongside [UI features](frontend/src/features/) |

See the [backend guide](backend/README.md) for provider configuration, knowledge
indexing, data imports and API details.

## Roadmap

- **Agent evaluations.** Measure investigation quality, tool selection, citation accuracy, handoffs, time to recovery and model cost against repeatable cases.
- **Production monitoring.** Deploy a persistent Kubernetes MCP server over Streamable HTTP. Extend coverage to more workload failures, node health and OpenShift operators.
- **External integrations.** Ingest Prometheus Alertmanager alerts and connect Dynatrace and ServiceNow through MCP for monitoring, incident and change context.
- **Dependency analysis.** Trace shared infrastructure across clusters and distinguish verified dependencies from suspected links.
- **Knowledge management.** Have a knowledge agent draft runbook updates from verified resolutions and flag stale guidance for review.
- **Autonomous CVE triage.** Refresh the official feed, check advisories against actual inventory and propose actions for affected clusters.
- **Production approvals and remediation.** Authenticate approvers, enforce role-based permissions and extend the supervised workflow to more changes with risk, capacity and recovery checks.
