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
2. **Week 3:** `k8s-monitoring-agent` (Cluster Monitoring Agent) reads pod status and events
   through read-only Kubernetes MCP. Start `k8s-triage-agent` when current container status shows
   `ImagePullBackOff`. Use matching events as evidence. An event alone cannot open
   an alert. Keep the lab separate from the sample snapshot and its fixed clock.
3. **Week 2:** cited retrieval for ImagePullBackOff. Extend coverage to additional alert types later.
4. ServiceNow integration for incidents and changes. Any write needs human approval first.
5. **Week 3:** `k8s-admin-agent` handles individually approved lab image changes.
   Broader remediation, change risk and capacity under a supervisor are future work.
6. A CVE agent to refresh the official Kubernetes feed and assess applicability against inventory.
   The current CVE card uses a saved public feed selection with simulated cluster matches.
7. **Future:** integrate Prometheus Alertmanager. Configure background triage by
   environment, cluster and alert type. Link matching reports to one investigation.
   Week 3 has no Prometheus dependency or rule delay.
8. **Required for production:** deploy the Kubernetes MCP server as a persistent
   Kubernetes workload. Connect `k8s-monitoring-agent` over Streamable HTTP. Keep the
   per-scan stdio process for the local Week 3 lab.

The long-term goal is autonomous investigation with human-approved remediation.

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
For any other missing checkout image, require a matching, unambiguous manifest
failure from the same pod and image. Restore only that pinned digest after
confirming a prior verified recovery for the same Deployment UID at an earlier
generation. Revalidate both the evidence and restore point before execution.
Opening the review, confirming a diagnosis, asking the assistant and monitoring
never authorize a write.
Check the whole Pod → ReplicaSet → Deployment ownership chain. A proposal is
valid for ten minutes and one decision. Record the decision before dispatch.
Never retry a write after an ambiguous result. Recheck recovery with fresh
observations. No automated rollback. Keep the approval ledger in PostgreSQL.

## Assistant and triage design

- **Central ownership with selective intelligence (C2).** The LangGraph
  `investigation-supervisor` owns all investigations from correlation through
  verified recovery. Route dashboard, assistant, record and worker requests
  through it. Keep simple record lookups outside the investigation graph.
  Prioritize pending groups before assigning `k8s-triage-agent`. Each specialist
  controls its own checks within the backend's scope and permissions.
- Routine supervision is deterministic. For conflicting pull signals, image pulls
  across namespaces or multi-namespace groups with a P1 incident, the supervisor
  can use LangChain Deep Agents on PostgreSQL sample records. Only delegate
  scoped symptom, timeline and reviewed guidance checks. Never enable default
  file, shell or general-purpose tools. Only counts, normalized categories and
  relative timing go to this planner. Preserve human handoffs and fall back to
  local checks on failure. Keep lab coordination local and preserve its
  separate, bounded triage planner. See [supervisor limits](backend/README.md#investigation-supervisor).
- Save assignments, checks, source references and disposition with each new
  assessment. Preserve historical assessments and their approval ledger.
  The supervisor cannot approve or execute changes.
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
- Keep `k8s-monitoring-agent` deterministic. It publishes the pod identity, image,
  current status, recognized error signals and matching event reasons to PostgreSQL.
  Keep raw cluster messages out of prompts and investigation history.
- `k8s-triage-agent` has two read-only modes. In the background it investigates active
  alerts autonomously, even when nobody has the dashboard or chat open. On demand, the
  assistant or another agent can request an investigation of a specific alert or group
  within its scope.
- In the Kubernetes lab use rules for a clear failure. On ambiguous evidence allow
  at most two GPT decisions to choose from remaining checks or request human review.
  Send only normalized signals, event reasons, counts and check names to the planner.
  Code owns the target, tool arguments, scope checks and final assessment. Recheck
  pod UID, container, image and state before reading events. Refresh guidance when
  new evidence changes the query. Use rules on planner failure and request human
  review when evidence is insufficient or conflicting. Save steps with the finding.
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
- Assign PostgreSQL UUIDs to records, investigations and triage runs. Preserve
  numeric joins and source references. Copy and look up full UUIDs, never a short
  display label. Keep identifiers out of the diagnostic fingerprint.
- **Agreed investigation design.** An investigation has its own stable identity and
  owns a shared chronological history. Link matching records to the active investigation
  as they arrive. Adding a record or starting another triage run preserves that identity.
  Each record keeps its source identity, metadata and source status. Track OpsPilot
  progress separately and show the relevant history on each linked record.
- A record can participate in multiple investigations. Distinguish records being
  investigated from supporting evidence. Preserve the findings, exact record versions
  and approvals associated with each run, even as the investigation's membership changes.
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
- **Agents:** LangGraph and LangChain Deep Agents. The assistant runs
  `select_context -> respond`. The supervisor runs
  `load_context -> correlate -> prioritize -> dispatch -> rank`. Preserve legacy Claude support and
  the fallback rules in `backend/app/agents/k8s_triage_agent/playbooks.py`. The UI shows which engine ran.
- **Kubernetes lab:** kind, kubectl for operator setup, containers/kubernetes-mcp-server
  v0.2.0 and the official Python MCP SDK. Use only `pods_list_in_namespace` and
  `events_list` with the dedicated reader. Run the monitor and optional standalone
  lab UI with `OPSPILOT_K8S_LAB=1` to use the isolated PostgreSQL schema. The collector never
  invokes kubectl. Set `OPSPILOT_TRIAGE_PLANNER=openrouter` in both processes
  to enable GPT check selection while leaving lab chat and retrieval local with
  `LLM_PROVIDER=''`. See [the lab guide](backend/lab/README.md).
- **Combined fleet:** Use `OPSPILOT_FLEET_LAB=1` on the main web server with
  `OPSPILOT_K8S_LAB` unset. Show `kind-dev01` under Development alongside the
  samples. Keep live scans, chat context, record IDs, approvals and triage caches
  separate from sample data. Scope live requests to the loopback-only `/live/api`
  routes. Image pull coverage alone cannot establish overall cluster health.
- **Lab execution:** Enable `OPSPILOT_K8S_ADMIN=1` only on the loopback main
  UI on port 8000 or standalone lab UI on port 8001 with `--no-proxy-headers`.
  Leave the monitor, assistant and triage read-only. Keep the SDK executor
  credentials outside the repository.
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
    backend/app/agents/supervisor/  lifecycle, dispatch and bounded Deep Agents coordination
    backend/app/agents/k8s_monitoring_agent/   lab pod status and event collection
    backend/app/agents/k8s_triage_agent/       investigation, correlation and ranking
    backend/app/agents/k8s_admin_agent/        approval, conditional patch and verification
    backend/app/tools/              shared read-only operational queries
    backend/app/tools/kubernetes/   scoped MCP client and normalized observations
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
`app.agents.assistant.run_assistant` and `app.agents.supervisor.run_triage` functions
from callers. Keep `app.agents.k8s_triage_agent.run_triage` as a compatibility entry point. Keep FastAPI dependencies in the API layer and application entry point.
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
  Keep clusters outside the five stories healthy, with no failing pods or alerts.
  Preserve the seeded story IDs and timestamps, one standalone warning on aks-dev01
  and a small set of acknowledged alerts for exercising queue filters.
- `data/as_of.txt` fixes "now" for the sample data. Delete it to use the real clock.
- `data/cve_feed_snapshot.json` is a selected snapshot of the Kubernetes official CVE feed.
  `vulnerabilities.csv` adds simulated cluster assignments and triage states. Regeneration is offline.
  Preserve source links, published dates, severity and the feed timestamp. Never describe a sample
  match as confirmed exposure. The public feed timestamp is separate from the operational sample clock.

## UI decisions

- Brand: a simplified blue compass, a 21px Inter Tight OpsPilot wordmark with Pilot in the primary
  accent, and the subtitle "Agentic SRE". The sidebar and compact mobile brand link to Overview.
  Use the same SVG mark for the favicon and theme-aware UI icon; keep brand styles in app.css.
- The hybrid Overview answers three questions about fleet health, work underway and
  human decisions. Center Ask OpsPilot and its suggested questions above the counts
  for clusters, firing alerts, open incidents and unique CVEs. Keep the health ring,
  investigation stages, attention inbox, agent status, measured outcomes and a
  Knowledge summary. Use clickable counts and keep long
  descriptions, tables and exercise controls on their own pages.
- Count each investigation once per store, using its current stage. A completed
  triage is distinct from a verified recovery. Only report measured timings on the
  live clock. Keep approvals linked to their original run. Run fleet investigation
  belongs in Investigations. Keep the engine and sources inside the investigation.
- Open Investigations on active cases. Keep filter and row selection on return
  from the preview or a saved assessment. Use the action, outcome, actor and time
  to distinguish entries. Keep technical run identifiers inside expanded details.
- Keep **Human review** local and tied to the latest saved assessment. Record
  actions, actor, timestamp and outcome. Offer bounded choices for context,
  checks, diagnosis, dismissal, manual verification and internal escalation.
  Operator reports are leads. Recheck evidence independently. Dismissal applies
  to one assessment and preserves source monitoring. Only verified recovery
  counts as resolution. Never send external notifications from an escalation.
- Lead investigation details with record metadata and a milestone timeline. Show
  the shared history as a thread of timestamped entries with the responsible agent
  or human, the action and outcome. Expand entries to inspect the run, checks,
  evidence, sources and decisions. Use the thread to open earlier assessments
  and return to the latest one. Keep chat and fresh triage in the top bar.
  Compare saved assessments and explain supervisor decisions from their recorded
  evidence without triggering triage. Keep change reviews in the investigation.
- Unhealthy means critical or degraded. Unknown is separate and stays in the
  fleet denominator. Show Production, Test and Development on Clusters and in fleet health. Open all
  three groups by default, ordered by health within each group. Keep firing alerts, not-ready nodes,
  degraded operators and Ask visible on mobile. Only Needs your attention has an Overview environment
  selector (All/Prod/Test/Dev, default All). Use loaded data without API calls or scroll resets.
- Cluster totals, incidents (P1/P2/P3 order with ownership) and CVEs always cover all environments.
  Group CVEs by advisory with links to the official sources. Keep simulated matches, triage status,
  next steps and history separate for each cluster.
- Keep the Assistant page focused on chat. Place Back, History and New chat above the conversation
  in the chat area. Keep the top bar for the tenant, theme control and profile. Omit the dashboard
  heading, reload controls, storage labels and scope dropdowns. Keep the composer visible
  while replies scroll. Put source links, model details and data timestamps under
  **View reasoning and sources**.
- The Overview launcher opens the full Assistant. On other work pages, center a compact
  Ask OpsPilot field in the top bar and open a side panel without losing page filters.
  Use the displayed finding and exact run for questions from an investigation.
  Ctrl+K or Cmd+K focuses the visible question field. Respect open dialogs.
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
- Keep the tenant name on the left of the top bar and the profile icon, display name
  and theme control on the right. The hardcoded profile is for display only. Keep sample
  and live snapshot times, dashboard refresh, last attempt and last successful scan
  separate in Agent activity, even if no findings changed.
- Knowledge opens on Dashboard. Count reviewed documents by stable filename and measure
  indexing and embedding coverage by passage. Show unavailable index data clearly in CSV mode.
  Dashboard counts open the filtered Library. Citations go directly to the exact reviewed
  passage. Keep drafts out of counts, search and browsing.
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
