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
  <a href="#local-development">Local development</a> ·
  <a href="#project-layout">Project layout</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

![OpsPilot fleet dashboard showing cluster health, open incidents by priority and the triage agent’s findings](assets/opspilot-dashboard.png)

## Features

- **Fleet health.** See which Kubernetes and OpenShift clusters need attention across all environments.
- **Autonomous triage.** OpsPilot investigates active alerts and updates findings as conditions change.
- **AI assistant.** Ask what changed, which workloads are affected and what to check next.
- **Continuous self-learning.** OpsPilot learns from reviewed runbooks and incident resolutions as your team adds them to the knowledge base.
- **Cited guidance.** Trace recommendations to runbooks and past incidents.
- **Investigation history.** Compare findings over time and review the evidence behind each one.
- **Vulnerability review.** Prioritize advisories by severity and see how to check for exposure.
- **Autonomous CVE triage (planned).** OpsPilot will assess newly published CVEs against cluster inventory, propose fixes and apply them to affected components.
- **Human-in-the-loop approval (planned).** Every write to a cluster or connected system will require explicit human approval of the action and its target.
- **MCP integrations (planned).** Connect to ServiceNow for incident management and Dynatrace for monitoring.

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

- **Live cluster integrations.** Connect Kubernetes and OpenShift through the Model
  Context Protocol (MCP) and trace dependencies across workloads and infrastructure.
- **Broader investigation coverage.** Expand the runbook library and evaluate agent
  recommendations against resolved incidents.
- **Vulnerability assessment.** Refresh the official Kubernetes CVE feed automatically
  and check applicability against component inventory.
- **ServiceNow integration.** Connect investigations to incident and change workflows.
- **Multi-agent remediation.** Coordinate specialized agents to assess risk and
  capacity, propose changes, apply them and verify recovery.
