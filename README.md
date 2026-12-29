<p align="center">
  <img src="frontend/public/logo.svg" width="76" height="76" alt="">
</p>

<h1 align="center">OpsPilot</h1>

<p align="center">
  <strong>Agentic SRE Platform for Kubernetes and OpenShift</strong>
</p>

<p align="center">
  OpsPilot brings autonomous triage to Kubernetes and OpenShift, from a single
  cluster to an entire fleet. Its agents investigate alerts, link related incidents
  and flag potential vulnerabilities for review. Engineers can ask the built-in
  assistant to investigate an issue, assess its impact and recommend a fix.
  OpsPilot learns from reviewed resolutions and applies those lessons to future
  investigations.
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#local-development">Local development</a> ·
  <a href="#project-layout">Project layout</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

<p align="center">
  <a href="assets/opspilot-dashboard.png">
    <img src="assets/opspilot-dashboard.png" width="600" alt="OpsPilot Overview in dark mode showing fleet health, the top-ranked finding, clusters grouped by environment, open incidents and CVEs to review">
  </a>
</p>

## Features

- **Fleet health.** Compare Kubernetes and OpenShift clusters across production, test and development. See which issues need immediate attention.
- **Alerts and incidents.** Search and filter by cluster, environment, status, severity or priority. Spot unassigned incidents and open related investigations.
- **Autonomous triage.** OpsPilot groups related alerts and ranks findings by urgency. Investigations run automatically when evidence changes or on demand.
- **AI assistant.** Ask what changed and which workloads are affected without leaving an alert or incident. Resume saved conversations from the investigation.
- **Investigation history.** Compare runs and inspect the exact alerts, incidents and changes behind each recommendation.
- **Agent activity.** Check the last successful scan, review recent investigations and see which firing alerts fall outside the ranked findings.
- **Knowledge Base and cited guidance.** Search reviewed runbooks and resolved incidents by platform and environment. Follow a citation to the exact passage behind a recommendation.
- **Continuous self-learning.** OpsPilot draws on new runbooks and incident resolutions as your team reviews and publishes them.
- **Vulnerability review.** Prioritize Kubernetes CVEs by severity, see which clusters need an exposure check and open the official advisory.

## Architecture

<p align="center">
  <a href="assets/opspilot-architecture.png">
    <img src="assets/opspilot-architecture.svg" width="100%" alt="The assistant and background monitor share a LangGraph triage agent. Both agents use PostgreSQL for operational records and knowledge retrieval, with optional hosted GPT. Live MCP integrations and human-approved remediation are planned.">
  </a>
</p>

## Local development

Start with Docker Compose, [uv](https://docs.astral.sh/uv/), Python 3.12+ and Node.js
with npm (22.12+ or 20.x from 20.19 onward). The local setup uses the bundled dataset
and runs without an AI provider key.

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

The React dashboard calls a FastAPI backend that runs two LangGraph workflows.
The assistant handles conversations and can invoke the same triage agent that runs
in the background. PostgreSQL keeps operational history separate from the reviewed
knowledge used for retrieval-augmented generation (RAG).

| Component | Location |
| --- | --- |
| Dashboard and chat | [React views, components and API client](frontend/src/) |
| Application server | [FastAPI entry point](backend/app/main.py), [API routes](backend/app/api/) and [operational queries](backend/app/tools/) |
| Agents | [Assistant](backend/app/agents/assistant/), [triage](backend/app/agents/triage/) and [background monitor](backend/app/workers/monitor.py) |
| Knowledge retrieval | [Runbooks and resolved incidents](knowledge/) and [LangChain indexing and retrieval](backend/app/rag/) |
| Model services | [Providers and embeddings](backend/app/llm/) and [usage and answer traces](backend/app/observability/) |
| Data and history | [Local dataset](data/) and [record storage and SQL](backend/app/storage/) |
| Infrastructure | [Docker Compose](compose.yaml) and [PostgreSQL with pgvector and pg_textsearch](database/) |
| Tests | [Backend test suites](backend/tests/) and frontend tests alongside [UI features](frontend/src/features/) |

See the [backend guide](backend/README.md) for provider configuration, knowledge
indexing, data imports and API details.

## Roadmap

- **MCP integrations.** Use the Model Context Protocol (MCP) to connect to Kubernetes
  and OpenShift for live cluster data, Dynatrace for monitoring and ServiceNow for
  incident and change management.
- **Dependency tracing.** Identify shared infrastructure behind failures and see
  which workloads a change could affect.
- **Broader investigation coverage.** Expand the runbook library and evaluate agent
  recommendations against resolved incidents.
- **Autonomous CVE triage.** Monitor the official Kubernetes CVE feed, check new
  advisories against cluster inventory and propose fixes for affected components.
- **Human-in-the-loop approval.** Require explicit human approval of the action and
  its target before every write to a cluster or connected system.
- **Multi-agent remediation.** Coordinate specialized agents to assess risk and
  capacity, apply approved fixes and verify recovery.
