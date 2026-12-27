# OpsPilot

The dashboard, assistant and LangGraph triage agent share a PostgreSQL database.
OpsPilot saves local investigations and their evidence. Clusters and external systems stay read-only.

## Run

Use Docker Compose, [uv](https://docs.astral.sh/uv/), Python 3.12+ and Node 20.19+.
From the repository root, create the ignored `.env` file once for the local database.
If that file already exists, add `OPSPILOT_DB_PASSWORD` there and keep its value private.

    (umask 077 && set -C && python3 -c 'import secrets; print("OPSPILOT_DB_PASSWORD=" + secrets.token_urlsafe(32))' > .env)

Start the database, import the included samples and run the app.

    docker compose up -d --build --wait db
    cd backend && uv sync
    uv run python -m app.ingest
    uv run python -m app.rag
    cd ../frontend && npm install && npm run build
    cd ../backend && uv run uvicorn app.main:app --port 8000   # open http://localhost:8000

PostgreSQL 18 listens on `127.0.0.1:55432`. Set `OPSPILOT_DB_PORT` in the root
`.env` to override the port. The named volume survives `docker compose down`.
Keep the original password for that volume. To use another PostgreSQL 18 database,
export `OPSPILOT_DATABASE_URL` for both the import and backend processes.

For a temporary CSV-only demo, set `OPSPILOT_STORAGE=csv` when launching Uvicorn.
This mode has no persistent history or worker. Database errors never switch modes automatically.

Add a package with `uv add <name>`. Commit both `pyproject.toml` and `uv.lock`.

Dev mode with hot reload: `npm run dev` in `frontend/` (port 5173, proxies /api to 8000).

The database image builds [pgvector](https://github.com/pgvector/pgvector) and
[pg_textsearch](https://github.com/timescale/pg_textsearch) for PostgreSQL 18.
The first build downloads and compiles the extensions. Existing volumes retain the
operational records and triage history.

## Assistant and knowledge search

Open **Assistant** and try these questions in order.

1. Why is ImagePullBackOff happening on aks-dev01?
2. How can we resolve this?
3. Have we seen this before?
4. Run fresh triage for ALR-364742

The first answer combines scoped operational evidence with sample knowledge.
Select an inline citation to inspect a record or read the exact passage. **Show recovery
steps** and **View similar incidents** keep the investigation in scope. **Run fresh triage**
saves a new finding with its runbook evidence. Commands are read-only examples and
OpsPilot never executes them.

Ask “Is this issue happening in other clusters?” to check for active alerts with the same
name elsewhere in the conversation's environment scope. The assistant keeps your original
cluster selected. **View reasoning and sources** lists which clusters it checked.

### Structured replies

- An image pull investigation separates symptoms, likely cause and recommended checks.
  The affected workloads and timeline come directly from the scoped records. Change
  times describe planned windows. A historical incident can offer a useful comparison
  even when the document does not identify a particular cluster.
- Cluster, alert and incident queries show counts and sortable tables over all matching
  rows. The model receives full-scope totals and up to 12 detailed records. Ask for
  triage history by record ID to see the five most recent saved runs and the total count.
- The assistant API returns a plain-text `answer` for chat history and an optional
  `report` for display. Image pull claims reference the one-based `sources` list.
  The backend checks citation indexes and required evidence types before displaying
  generated guidance. If validation fails it builds a local report from the evidence.
  Operators still need to confirm the cause.

**Local mode** works without a provider key. Run `uv run python -m app.rag --keywords-only`
to index the sample corpus without embedding calls. Search uses BM25 and the assistant
quotes sections directly. Ordinary questions use the existing data lookup.

### Inspecting an answer

Open **View reasoning and sources** below a reply. **Operational evidence** shows
the scoped sample records that informed it. For image pull investigations, **Knowledge
search** shows the enriched query, scope and passage rankings. BM25 is shown as
positive relevance and cosine similarity as one minus vector distance. Hybrid
ranking adds `1 / (60 + rank)` for each list where the passage appears.

Compare the retrieval order with the actual passages available to the answer.
For recovery questions, OpsPilot moves recovery instructions to the front.
Citation numbers follow the final answer, so a high-ranking passage can be uncited.
The panel describes the application's decisions and evidence. It never requests
or displays a model's private reasoning.

The time beside the panel measures server processing through answer validation.
**Model usage** covers calls made for this request, including any fresh triage and
query embeddings. Costs come from the provider's response, as described in
[OpenRouter's usage accounting guide](https://openrouter.ai/docs/cookbook/administration/usage-accounting).
Missing amounts appear as unavailable or partial. No price estimates are applied.

By default, traces stay in the current browser conversation. Follow-ups send up to
ten earlier messages as text only. **New chat** clears this context. Triage history
and the reviewed knowledge index are stored separately.

For a local sample audit, run `uv run python -m app.ingest` from `backend/` once
to add the table to an existing database. Start the backend with
`OPSPILOT_SAVE_TRACES=1 uv run uvicorn app.main:app --port 8000` to save new
questions, answers, evidence, citations and usage to `assistant_traces`. Use only
invented data. Saved rows persist until removed by the database owner, even if
you clear chat. OpsPilot never retrieves them for future answers. There is no
public endpoint for reading earlier traces. CSV mode always keeps traces session-only.

### Hosted models

For **OpenRouter**, keep the existing database settings in the ignored root `.env`
and add these settings. The two model names shown are the defaults.

```dotenv
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=
LLM_MODEL=openai/gpt-5.4-mini
EMBEDDING_MODEL=openai/text-embedding-3-small
```

Set the key locally using your [OpenRouter account](https://openrouter.ai/keys).
Keep it out of chat, source control and frontend settings. The server uses
`https://openrouter.ai/api/v1` for generation and embeddings. Chat and triage
need a model with structured outputs. The database expects 1,536-dimensional
embeddings.

For **direct OpenAI**, set `LLM_PROVIDER=openai` and supply `OPENAI_API_KEY`.
The default OpenAI models are the same. Both forms of their names work with
either provider. An explicit provider never borrows another provider's key.
Without `LLM_PROVIDER`, the app checks direct OpenAI first, then OpenRouter,
then the legacy `ANTHROPIC_API_KEY` environment variable for Claude chat and triage.
The legacy `OPSPILOT_GPT_MODEL` setting still works when `LLM_MODEL` is absent.

After adding your key or changing embedding models, run this from the repo root.

```sh
cd backend
uv run python -m app.rag
```

The command reports document, passage and embedding counts. Existing vectors
can be reused across gateways for the same OpenAI model. Retrieval skips vectors
from a different model. The server rereads the root file for new requests and
shell settings take priority. Use **Run fresh triage** to review an existing
investigation with a new model. Saved findings retain their original model.

Hosted generation and retrieval can send questions, sample passages and scoped
evidence to the selected service and its model provider. API charges can apply,
including for new background investigations. Existing local fallbacks remain
available when the selected key is missing or a request fails.

Put reviewed procedures in `knowledge/runbooks/kubernetes/` or
`knowledge/runbooks/openshift/` and historical cases in `knowledge/resolved_incidents/`.
The indexer scans both collections recursively and skips `drafts/` folders.
Keep drafts in `knowledge/drafts/` until reviewed. Each filename must be unique
across the corpus. Moving a file between folders preserves its citation IDs and
embeddings when the filename and contents stay the same.

The importer splits Markdown at level-two headings and caps each passage at 300 words.
The line after the document title specifies type, platform, environment and category,
for example `case | aks | dev | access`. Rerun ingestion after editing the corpus.
Only new or changed passages need embedding when the model stays the same. Search filters by platform and environment
before ranking. Semantic search uses `text-embedding-3-small` with 1,536 dimensions.
Reciprocal Rank Fusion combines ten candidates from each retrieval method and
returns at most five. The assistant checks GPT citation numbers against the supplied
passages and records. Missing embeddings or a provider failure leave local search
available. The reply identifies which engine and search method were actually used.

## Layout

OpsPilot runs as one Python application with a separate monitor process.
The [assistant](backend/app/agents/assistant/graph.py) selects the evidence for a
question and returns a scoped reply. For a fresh investigation it calls the same
[triage graph](backend/app/agents/triage/graph.py) as the monitor. Triage loads
context, correlates alerts, reasons over evidence and ranks findings.

| Where to look | Responsibility |
| --- | --- |
| `backend/app/main.py`, `api/` | Serve the React build and handle dashboard, assistant, record and triage requests. |
| `backend/app/agents/assistant/` | Route follow-ups, request triage and prepare cited answers and reports. |
| `backend/app/agents/triage/` | Group alerts, link incidents and changes, and produce findings with model or playbook reasoning. |
| `backend/app/tools/` | Share read-only operational queries between the dashboard and chat. |
| `backend/app/rag/` | Chunk reviewed documents, index passages, combine BM25 and vector matches, and check citations. |
| `backend/app/storage/` | Read snapshots, import samples and save record versions and investigation evidence. SQL lives in `sql/`. |
| `backend/app/llm/`, `observability/` | Configure providers, create embeddings, measure usage and optionally save traces. |
| `backend/app/core/`, `workers/` | Define shared settings and exceptions in `core/`. Run the background scan in `workers/monitor.py`. |
| `backend/tests/` | Group checks by agent, API, retrieval, provider and database integration. |
| `frontend/src/` | Keep screens and their tests in `features/`, reusable UI in `components/` and requests in `services/`. |
| `data/`, `knowledge/` | Store operational fixtures and the reviewed knowledge corpus separately. |

Each agent owns its LangGraph workflow, schemas and prompts. Callers use
`from app.agents.assistant import run_assistant` or
`from app.agents.triage import run_triage`. The [project skills](.agents/skills/README.md)
guide development of the repository itself.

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

Open **Assistant** from the sidebar, **Ask OpsPilot** on Overview or a contextual **Ask** action.
Chat covers cluster health, active alerts, related incidents, changes, triage and CVEs.
General questions start across the fleet. Name a cluster or environment in your question
to narrow the conversation. A contextual **Ask** action can select a cluster for you.
The current scope appears below the message box and carries over to follow-ups.
**New chat** cancels pending requests, clears the conversation and returns to the full fleet.
Overview filters and dashboard reload controls stay separate from chat. The conversation
survives navigation between views and resets on browser refresh. No cluster or ServiceNow
writes are performed.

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

## Operational records

The importer reads the sample CSVs, saved CVE feed and `as_of.txt` as one complete snapshot. Run
`uv run python -m app.ingest` from `backend/` after editing or regenerating the files.
Then choose **Reload data** in the dashboard. Remove the sample clock before import
to use the system clock. Dashboard reloads read PostgreSQL directly.

Each record retains its source, type, source ID and cluster scope. Common fields
are stored alongside type-specific JSONB attributes. Public CVEs and simulated
cluster assessments have separate identities. The importer preserves previous
versions, including when a row disappears from a subsequent snapshot. Reimporting
the same rows keeps the same record IDs and adds no versions. Records marked
absent remain available through history. An absent row does not prove resolution.

## Triage history

Open **Alerts**, find **ImagePullBackOff** on `aks-dev01` and choose **History**.
Expand a run to see the finding and the evidence versions. **Run fresh triage in
Assistant** investigates the selected alert and its group. Try asking
“Show triage history for ALR-364742” or “Run fresh triage for ALR-364742”.
Incidents and CVE assessments also have a History view.

An investigation groups runs for the same set of alert records on one cluster.
Each run links the subjects and supporting context to immutable record versions.
An incident or change listed as context needs verification before attributing a cause. Unreviewed
findings stay in operational history, separate from the reviewed RAG corpus.

Run the independent monitor in a second terminal from `backend/`.

    uv run python -m app.monitor --once    # one scan
    uv run python -m app.monitor           # repeat every 60 seconds

The worker checks active alerts and skips unchanged evidence. Acknowledging
an alert alone does not start another investigation. An already acknowledged
group gets a baseline on first observation. New symptoms, severity changes and
changes to relevant evidence trigger analysis. Explicit runs bypass reuse.
Dashboard alert counts, cluster status and automatic dashboard findings use
firing alerts. Acknowledged alerts remain in the **Active alerts** view.

Dashboard responses are cached for up to 60 seconds per environment. A changed
import invalidates the cache. OpsPilot rejects findings when evidence changes
while a run is in progress. **Run triage** refreshes the whole dashboard.

### Local API

| Request | Result |
| --- | --- |
| `GET /api/records?env=dev&kind=alert&source_id=ALR-364742` | Find the internal record ID. Optional filters include `cluster` and `include_removed`. |
| `GET /api/records/{record_id}/history?env=dev` | Record versions and linked runs, newest first. |
| `POST /api/records/{record_id}/triage?env=dev` | Fresh triage for an active alert and its group. |
| `POST /api/triage/run?env=all` | Fresh dashboard triage across environments. |

## Checks

    cd backend && uv run python -m unittest discover -s tests -v
    OPSPILOT_TEST_POSTGRES=1 uv run python -m unittest discover -s tests -v
    cd ../frontend && npm test && npm run build

The second command includes PostgreSQL integration tests. They create and remove
isolated temporary schemas in the configured database. Use the local demo database.
Backend tests use temporary samples and simulated provider responses. Frontend tests use Node's
built-in runner to check request cancellation, late responses and error recovery.

## Roadmap

The long-term goal is for OpsPilot to investigate issues independently, propose a
remediation and ask an operator to approve it. OpsPilot will then execute the approved
change and verify recovery. For an image pull failure, that means checking that the
affected workloads can pull their images, the pods become Ready and new pull errors stop.
The current release keeps external systems read-only.

1. Operational records, triage history, dashboard and assistant in PostgreSQL
2. Live data through the Kubernetes/OpenShift MCP server, read-only
3. Extend the ImagePullBackOff knowledge workflow to more types of alerts
4. ServiceNow incident and change integration, with approval before any write
5. More agents (remediation, change-risk, capacity) with a supervisor
6. CVE feed updates and inventory-based applicability assessment
