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

1. **Done:** a dashboard, scoped assistant and read-only triage agent backed by PostgreSQL.
2. Live data from a Kubernetes/OpenShift MCP server, read-only.
3. **Week 2:** cited retrieval for ImagePullBackOff. Extend coverage to additional alert types later.
4. ServiceNow integration for incidents and changes. Any write needs human approval first.
5. More agents (remediation, change risk, capacity) under a supervisor.
6. A CVE agent to refresh the official Kubernetes feed and assess applicability against inventory.
   The current CVE card uses a saved public feed selection with simulated cluster matches.

The long-term goal is autonomous investigation with human-approved remediation.
OpsPilot investigates independently, proposes a specific change and waits for an
operator's approval. It then executes only the approved action on the approved target
and checks fresh evidence to determine whether the issue has cleared. If recovery
cannot be verified, report what remains unresolved.

Keep external systems read-only until a phase explicitly implements approval and
execution. OpsPilot can persist its own records and investigation history.

## Assistant and triage design

- The assistant uses a hybrid approach. Answer from current evidence, existing findings
  and retrieved knowledge when sufficient. Offer a fresh investigation when needed and
  invoke triage when the operator explicitly requests it.
- Keep **View reasoning and sources** tied to the exact evidence for each answer.
  Show the scoped records, query, rankings, passages, citations and measured usage.
  Exclude private model reasoning and raw provider payloads. Never replay the trace
  in chat history. PostgreSQL trace retention is opt-in via `OPSPILOT_SAVE_TRACES=1`
  in the server process. Keep audit data separate from triage history and RAG.
- Preserve the plain-text chat answer alongside structured reports. Build scoped tables,
  totals and timelines from records. Let GPT draft cited summaries, assessments and checks.
  Validate the source numbers before rendering. Keep historical case scope independent of
  the current cluster. Treat planned change windows as leads and never execute example commands.
- The triage agent has two read-only modes. In the background it investigates active
  alerts autonomously, even when nobody has the dashboard or chat open. On demand, the
  assistant or another agent can request an investigation of a specific alert or group
  within its scope.
- Continue monitoring acknowledged alerts until resolution. Reinvestigate them
  automatically only when severity, symptoms or relevant evidence change.
  Acknowledgment alone does not trigger another run. On-demand triage remains available.
- Both modes use the same investigation logic and return findings with supporting
  evidence and citations. Neither mode changes clusters or incident records.

## Operational records and triage history

- PostgreSQL is the central operational store. CSVs supply the initial sample import
  and explicit reimports. The dashboard, assistant and agents read the database.
  Keep CSV mode available for isolated tests and lightweight demos.
- Use a shared records table with common fields and JSONB attributes. Add dedicated
  detail tables when a record type needs them. Keep operational history separate from
  the reviewed material used for RAG.
- Persist every alert, incident, change, CVE and future operational item as a record
  in PostgreSQL, including items that have never been triaged. Retain the source
  identity so repeated imports can update the same record.
- Link each background or on-demand investigation to the records it examined. A single
  investigation can cover several records, and each record can have many investigations.
  Preserve earlier findings and the evidence used for each run.
- Keep public CVE advisory information separate from each cluster's simulated assessment.
  Triage on one cluster must not change the status of another cluster's assessment.

## Week 2 RAG design

- Run `uv run python -m app.rag` from `backend/` to index reviewed Markdown under
  `knowledge/runbooks/` and `knowledge/resolved_incidents/`. Keep unreviewed material
  in `knowledge/drafts/`. Use unique, stable filenames across collections so citations
  survive folder moves. Keep incident comparisons separate from current observations.
- Use OpenRouter for generation and embeddings via `langchain-openai`. Set
  `LLM_PROVIDER=openrouter` with `OPENROUTER_API_KEY` in the environment or ignored
  root `.env`. Support direct OpenAI with `LLM_PROVIDER=openai` and `OPENAI_API_KEY`.
  Default to `openai/gpt-5.4-mini` and `openai/text-embedding-3-small` (1,536 dimensions).
  Use `LLM_MODEL` and `EMBEDDING_MODEL` for overrides. Keep model spaces separate.
  With no key, keep BM25 and directly cited excerpts available. Label the
  retrieval mode and answer engine separately. Never invent a citation.
- Use LangChain Documents and Markdown and recursive text splitters. Keep the
  original scope, title, section and passage text stable when adding metadata.
  Index through LangChain's indexing API and the PostgreSQL document index.
  Rebuild the record manager from the locked corpus for each import. Publish
  additions, removals, metadata updates and vector backfill in one transaction.
- Use the shared LangChain `HybridRetriever` for both agents. Keep `PGVectorStore`
  for vector search and `pg_textsearch` for BM25. Apply the same metadata filters
  before each top-ten search. Unknown platforms and environments admit only global
  material for that field. Keep conflicting symptom categories eligible.
- Fuse scoped keyword and cosine-distance results using Reciprocal Rank Fusion.
  Rank by preferred category and section purpose, then by fusion score. Show
  eligibility filters, preferences and original scores in the assistant trace.
  Pass at most five sections to GPT. Keep the exact retrieved runbook passages
  with fresh image-pull triage findings.
- Use the existing sample alerts, incidents and changes as evidence for triage. Start with
  the `ImagePullBackOff` investigation on `aks-dev01`.
- Split sample runbooks and resolved incident notes into passages, embed and store them,
  then retrieve relevant passages to generate cited answers about likely causes and recovery.
- Run PostgreSQL locally in one Docker container for the Week 2 RAG demo. Use `pgvector`
  for semantic search and `pg_textsearch` for BM25 keyword search in the same database.
- Limit hybrid search to passages applicable to the platform and environment. Combine BM25
  matches for alert names and error messages with semantic matches for similar symptoms.
  Keep the source and section of each passage so operators can check the citations.
- Use hosted GPT for the training demo. Production should also use a hosted model service,
  such as Azure OpenAI. The production knowledge database and retrieval software must be
  open source and support self-hosting without a vendor subscription.

## Dependency tracing after Week 2

- Trace dependencies in both directions. Identify shared infrastructure behind failing workloads
  and list applications, pods, namespaces and clusters that depend on a changed resource, including
  workloads with no alerts. Use inventory or configuration to confirm links. Show leads from incident
  notes and alert patterns as suggested checks with their sources.
- Use a five-minute freshness window for dependency observations.
  At the start of triage, recheck a dependency if its last successful verification predates the
  failure or is older than five minutes. Reuse the observation for follow-ups within that window
  unless a relevant change or conflicting evidence calls it into question.
- If verification fails, label the observation as last known and show its verification time.
  Keep earlier observations with the investigation so later answers can cite what was known then.

## Stack (approved)

- **Backend:** Python 3.12+, FastAPI, pandas. Managed with `uv` (`pyproject.toml`, `uv.lock`).
- **Operations database:** PostgreSQL 18 in Docker Compose, Psycopg 3 and python-dotenv.
- **RAG:** LangChain Core, langchain-text-splitters, langchain-postgres with
  SQLAlchemy and psycopg, pgvector and pg_textsearch.
- **Agents:** LangGraph. The assistant runs `select_context -> respond`. Triage runs
  `load_context -> correlate -> reason -> rank`. Preserve legacy Claude support and
  the fallback rules in `backend/app/agents/triage/playbooks.py`. The UI shows which engine ran.
- **Frontend:** React 19, Vite 8, Recharts 3, lucide-react. Node 20.19+.
- **UI theme:** Adminator v4.5.1 by Colorlib, MIT licensed. Its SCSS is vendored unchanged in
  `frontend/src/vendor/adminator/` with its LICENSE. Keep the footer credit. Build UI with Adminator's
  class names and CSS variables (`--primary`, `--danger`, `--bg-card` and so on) so light and dark
  mode both work. OpsPilot-only styles go in `frontend/src/app.css`. No Tailwind.
- Fonts are self-hosted through `@fontsource` packages.

## Layout

    .agents/skills/                 project coding-assistant skills
    backend/app/main.py             FastAPI assembly and frontend serving
    backend/app/api/                HTTP routes, scope checks and dashboard cache
    backend/app/agents/assistant/   chat routing, investigation reports and replies
    backend/app/agents/triage/      correlation, reasoning, playbooks and ranking
    backend/app/tools/              shared read-only operational queries
    backend/app/rag/                chunking, indexing, hybrid retrieval and citations
    backend/app/storage/            records, sample import, history and SQL in sql/
    backend/app/llm/                hosted model selection and embeddings
    backend/app/observability/      model usage and optional answer traces
    backend/app/workers/            independent background monitor
    backend/app/core/               shared paths, scope definitions and exceptions
    backend/tests/                  agents, API, RAG, providers and PostgreSQL integration
    data/                           sample CSVs and generate_sample_data.py
    knowledge/                      runbooks and resolved incidents
    frontend/src/App.jsx            navigation, dashboard and chat session
    frontend/src/features/          overview, assistant, triage, records, alerts, activity and knowledge
    frontend/src/components/        shared UI and formatting
    frontend/src/services/          API client and dashboard loading

Keep each agent's graph, prompts and schemas in its package. Use the public
`app.agents.assistant.run_assistant` and `app.agents.triage.run_triage` functions
from callers. Keep FastAPI dependencies in the API layer and application entry point.
Keep the `app.ingest`, `app.rag` and `app.monitor` commands working.

## Run

    # Set OPSPILOT_DB_PASSWORD in the ignored root .env as described in README.md.
    docker compose up -d --build --wait db
    cd backend && uv sync && uv run python -m app.ingest
    uv run python -m app.rag
    cd ../frontend && npm install && npm run build
    cd ../backend && uv run uvicorn app.main:app --port 8000    # http://localhost:8000

Dev mode: `npm run dev` in `frontend/` (port 5173, proxies `/api` to 8000).
Run `uv run python -m app.monitor` separately from `backend/` for background triage.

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
- Keep the compact assistant launcher above fleet health and the leading finding. On phones show the
  finding first. Investigate opens that exact finding. Ask OpsPilot includes its alert and cluster.
  Keep the engine and sources inside the investigation. Distinguish agent rank from incident priority.
- Show Production, Test and Development separately in fleet health and the Clusters card. Open all
  three groups by default, ordered by health within each group. Keep firing alerts, not-ready nodes,
  degraded operators and Ask visible on mobile. Only the immediate-attention card has an environment
  selector (All/Prod/Test/Dev, default All). Use loaded data without API calls or scroll resets.
- Cluster totals, incidents (P1/P2/P3 order with ownership) and CVEs always cover all environments.
  Group CVEs by advisory with links to the official sources. Keep simulated matches, triage status,
  next steps and history separate for each cluster.
- Keep the Assistant page focused on chat. Omit the dashboard heading, reload controls, storage labels
  and scope dropdowns. Keep the composer visible while replies scroll. Put source links, model details
  and data timestamps under **View reasoning and sources**.
- General chat starts across all environments. Use the Overview launcher, contextual Ask actions or a
  question naming a cluster or environment to narrow scope. Display active scope as text. **New chat**
  clears the active conversation and cancels pending requests. Overview filters are independent of chat.
  Chat stays read-only. Claude is optional and offline replies use data lookup.
- Keep the 25 most recent conversations on the current browser, up to 40 messages each.
  Keep reports and citations, omit traces, and send only the last ten messages as plain text
  with the active scope and optional record and run IDs. Recheck context against current evidence.
  Keep chat history separate from PostgreSQL investigations and the reviewed knowledge index.
- Alert and incident queues use local search, filters, sorting and pagination. Preserve filters
  when returning from record details, contextual chat and investigations. Link saved findings
  to their original record versions. A verified alert resolution needs newer evidence explicitly
  resolving every subject alert. Service recovery needs separate confirmation.
- Agent activity separates dashboard coverage, snapshot time and worker scans. Display the last
  successful scan even if no findings changed. Knowledge Base lists only reviewed passages and
  shows their applicable scope and indexing status. Keep drafts out of search and browsing.
- For follow-ups asking whether an issue is happening on other clusters, compare firing and
  acknowledged alerts by alert name within the allowed environment. Keep the original cluster in
  focus, give a short snapshot-based answer and show coverage in the trace. Skip triage and RAG.
- Status is never color alone: always a marker or badge plus a word.
- Critical counts are red, even where Adminator would use its green emphasis.
- The alerts view shows **Active alerts**: firing and acknowledged, with an explicit status badge.
  Overview alert KPIs and cluster status use firing alerts only. Background triage follows
  the acknowledged-alert policy above.
- Explicit dashboard reloads hide old data while loading. Superseded requests are cancelled and
  cannot update the dashboard. Local card filters do not reload dashboard data.

## Data refresh and checks

- Triage caches results per environment for up to 60 seconds. Database imports invalidate
  the cache when the snapshot changes. CSV mode tracks file changes directly. The dashboard
  can reuse saved findings for unchanged evidence. Run fleet investigation forces fresh analysis and
  refreshes the dashboard. Reject results if inputs change during analysis.
- Backend regression checks: `cd backend && uv run python -m unittest discover -s tests -v`.
  Tests use temporary sample data and mock provider calls. Set `OPSPILOT_TEST_POSTGRES=1`
  to include integration tests in isolated temporary schemas on the local database.
- Frontend regression checks: `cd frontend && npm test`. Uses Node's built-in test runner.
- Build check: `cd frontend && npm run build`.
