# OpsPilot backend guide

Start with [local development](../README.md#local-development) to run the dashboard and API.
File paths in this guide are relative to the repository root. Run `uv` commands from
`backend/` unless the example includes `cd backend`.

- [Database and CSV mode](#database-and-csv-mode)
- [Kubernetes lab with live pod status and events](lab/README.md)
- [Investigation supervisor](#investigation-supervisor)
- [Assistant and knowledge search](#assistant-and-knowledge-search)
- [Hosted models](#hosted-models)
- [Maintaining the LangChain knowledge index](#maintaining-the-langchain-knowledge-index)
- [Sample data](#sample-data) and [CVE samples](#cve-samples)
- [Operational records](#operational-records), [triage history](#triage-history) and [local API](#local-api)

## Database and CSV mode

PostgreSQL 18 listens on `127.0.0.1:55432`. Set `OPSPILOT_DB_PORT` in the root
`.env` to override the port. The named volume survives `docker compose down`.
Keep the original password for that volume. To use another PostgreSQL 18 database,
export `OPSPILOT_DATABASE_URL` for both the import and backend processes.

For a temporary CSV-only demo, set `OPSPILOT_STORAGE=csv` when launching Uvicorn.
This mode has no persistent investigation history or worker. Database errors never switch modes automatically.

The database image builds [pgvector](https://github.com/pgvector/pgvector) and
[pg_textsearch](https://github.com/timescale/pg_textsearch) for PostgreSQL 18.
The first build downloads and compiles the extensions. Existing volumes retain the
operational records and triage history.

Use `uv add <name>` to add a Python dependency. Commit both `pyproject.toml` and `uv.lock`.

## Investigation supervisor

The dashboard, background worker, record actions and Assistant use
`app.agents.supervisor.run_triage`. The supervisor correlates active records,
prioritizes pending groups by operational score and assigns the Kubernetes
triage specialist. Unchanged scans reuse earlier work. A fresh request appends
an assessment to the same investigation. Acknowledging one member keeps the
group intact. Dashboard coverage still counts firing alerts only.

**Routine cases** use zero supervisor model calls. The specialist's existing
model, embedding and lab planner settings are independent. The supervisor also
tracks human review, approval, application and verification from the original
evidence and change ledger. Only the executor's verified recovery closes a case.
Source alerts clearing alone cannot verify service recovery.

**[Human review](lab/README.md#handle-needs-review)** uses the local
`POST /api/investigations/{run_uid}/review` endpoint (add `/live` for the combined
fleet lab). The server validates action and choice against the latest assessment
and checks the previous decision ID under the investigation lock. PostgreSQL
stores decisions in `investigation_reviews` with the reviewed assessment.
A requested check and its new assessment commit together. Dismissal and local
assignment preserve source alerts. The executor checks manual recovery without
issuing a patch. A Kubernetes change always needs its own one-use approval.

**Additional checks** apply to conflicting pull errors, multi-namespace image
pulls, multi-namespace groups with a P1 incident, and specialist handoffs.
By default, PostgreSQL sample investigations use the configured OpenRouter or
OpenAI provider for [Deep Agents](https://docs.langchain.com/oss/python/deepagents/customization)
planning when available. Set `OPSPILOT_SUPERVISOR=rules` in the web and worker
process environments to disable hosted coordination. CSV, missing credentials
and the live lab use local coordination. The lab's existing specialist still
has at most two optional planning decisions.

- Each session can delegate two different checks and use up to three supervisor
  model calls. A batch permits hosted planning for the first two eligible cases,
  with a shared 20-second planning window and a six-second provider timeout.
- Delegates compare symptoms, check incident and change timing, or inspect
  coverage of runbooks already retrieved for that case. They access only the
  assigned records and passages. The planner sees categories, counts and time
  offsets. It cannot change scope, open files, run commands or approve a change.
- Invalid choices, timeouts and provider errors retain finished checks and use
  rules for remaining work. Conflicting pull errors require human review.
- PostgreSQL stores the assignment, mode, selected checks, source references
  and outcome with the immutable finding. Earlier runs retain their original
  history. Independent sample clusters can progress concurrently. Overlapping
  requests share cluster locks. A lost transaction rolls back and the next
  scan can retry the investigation. External writes are never replayed.

To inspect the decision, open **Investigations**, select **Registry access denied**
on `aks-dev01` and choose **Open investigation**. Enter “Run fresh triage” in
the top bar. Expand the supervisor entry in **Investigation history**.
The same path runs when you ask the Assistant
“Run fresh triage for ALR-364742”. A planned change window is a lead. You
still need evidence of execution and a shared identity to establish causality.

## Assistant and knowledge search

Start a conversation from **Ask OpsPilot** on Overview or choose **Ask** beside a cluster.
The scope below the message box carries over to follow-ups. Dashboard filters operate
independently. **New chat** cancels pending requests and returns to the full fleet.
Open **History** in Assistant to resume or delete a conversation after a refresh.
The browser keeps up to 25 recent conversations with 40 messages each, including
structured reports and citations. Anyone with the same browser profile can read them.
If local storage is unavailable, history lasts only until the page reloads.

Use **Ask OpsPilot** on the Overview to open the Assistant. On other work pages,
ask in the top bar to open a side panel. Press Ctrl+K or Cmd+K to focus the question field.
When viewing a saved investigation, the question includes the selected run and alert.
Expand it to continue in the full Assistant and use **Back** to return to the queue.
Saved investigations link to related chats on the same browser. Short follow-ups can
refer to the selected record. OpsPilot checks the record against the current scope.

Open **Knowledge** to see reviewed document counts by category and check how many
passages have been indexed and embedded. Select a count to browse the **Library**
by keyword, document type, category, platform, environment or index status.
Scope filters include global passages.
Citations open the matching section. The original excerpt stays with the answer
even when the reviewed document changes.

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
The trace distinguishes required metadata filters from ranking preferences.
Recovery questions prefer recovery sections. Verification questions prefer
verification sections, followed by recovery instructions when available.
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
shell settings take priority. Ask “Run fresh triage” to review an existing
investigation with a new model. Saved findings retain their original model.

Hosted generation and retrieval can send questions, sample passages and scoped
evidence to the selected service and its model provider. API charges can apply,
including for new background investigations. Existing local fallbacks remain
available when the selected key is missing or a request fails.

### Maintaining the LangChain knowledge index

Put reviewed procedures in `knowledge/runbooks/kubernetes/` or
`knowledge/runbooks/openshift/` and historical cases in `knowledge/resolved_incidents/`.
The indexer scans both collections recursively and skips `drafts/` folders.
Keep drafts in `knowledge/drafts/` until reviewed. Each filename must be unique
across the corpus. Moving a file between folders preserves its citation IDs and
embeddings when the filename and contents stay the same.

The second line specifies document type, platform, environment, category,
alert name and component. Section tags describe what the passage helps an operator do.

```markdown
# ImagePullBackOff troubleshooting
runbook | all | all | access | ImagePullBackOff | container_registry

## [diagnosis] Registry authentication
Identify the pull identity and verify its access to the requested repository.

## [verification] Confirm recovery
Check each affected workload for a successful pull and Ready pods.
```

Use `runbook` or `case` as the document type. Supported section tags are
`overview`, `diagnosis`, `recovery`, `verification` and `case`. Four-field legacy
headers default to global alert and component scope. The indexer accepts plain
headings as general guidance or historical case material.

1. **Chunking.** LangChain's `MarkdownHeaderTextSplitter` separates level-two
   sections. `RecursiveCharacterTextSplitter` splits long sections into passages
   of up to 300 words with up to 30 words of overlap within a section.
2. **Indexing.** LangChain's `index()` compares the full reviewed corpus with a
   record manager initialized from PostgreSQL for each run. The `KnowledgeIndex`
   adapter writes changes and removes obsolete passages. New alert, component
   and section labels can be updated without replacing the citation or vector.
   Changes and embedding backfill commit together. Failed imports roll back.
3. **Retrieval.** Both the assistant and triage use a LangChain `HybridRetriever`.
   The two searches share filters for platform, environment, alert, component,
   document type and category. A scope of `all` admits global guidance for that
   field. A missing pull secret points to access checks. An ambiguous “not found”
   or conflicting error messages keep access and manifest guidance eligible.
4. **Ranking.** `PGVectorStore` reads the existing 1,536-dimensional vectors
   and `pg_textsearch` scores keywords with BM25. The retriever combines up to
   ten results per method. Preferred categories and section types come first,
   with reciprocal rank fusion ordering passages within each group. At most
   five passages reach the assistant. When vectors are unavailable, BM25 still
   supplies cited material.

For an existing checkout, run `uv sync` and `uv run python -m app.rag --keywords-only`
from `backend/` to add the metadata columns and refresh labels without model calls.
Use `uv run python -m app.rag` after content changes to fill missing or changed
embeddings. The command synchronizes the whole reviewed corpus. Removing a
document from the reviewed folders removes its passages on the next successful run.

## Sample data

The sample generator creates one cluster per platform and environment by default.
Seven of the twelve clusters have no active issues. Five seeded scenarios account
for 26 firing and three acknowledged alerts. Health follows the current alerts,
node status and operator status. Regenerating the sample preserves the seeded
alert IDs for the default fleet.
Names such as `aks-dev01`, `eks-test01`, `gke-prod01` and `ocp-prod01` follow
`<platform>-<env><nn>`. This command replaces the sample files with three production
clusters and two test clusters per platform, keeping one development cluster per platform.

```sh
uv run python ../data/generate_sample_data.py --prod 3 --test 2
```

For different counts by platform, edit `PLATFORM_COUNTS` in the
[generator](../data/generate_sample_data.py). [Reimport the snapshot](#operational-records)
to see the changes in PostgreSQL.

## CVE samples

`data/cve_feed_snapshot.json` contains three real advisories selected from the
[official Kubernetes CVE feed](https://kubernetes.io/docs/reference/issues-security/official-cve-feed/),
with IDs, severities, publication dates, source URLs and the feed update timestamp. The generator reads
this snapshot offline to produce `data/vulnerabilities.csv` with **simulated cluster assignments
and triage statuses**. A sample match does not establish exposure. Confirm applicability using
component inventory, configuration and provider advisories, including for managed clusters.

The public feed timestamp is independent of the operational sample clock.

## Operational records

The importer reads the sample CSVs, saved CVE feed and `as_of.txt` as one complete snapshot. Run
`uv run python -m app.ingest` from `backend/` after editing or regenerating the files.
Then choose **Refresh** in the dashboard. Remove the sample clock before import
to use the system clock. Dashboard reloads read PostgreSQL directly.

Each record retains its source, type, source ID and cluster scope. Common fields
are stored alongside type-specific JSONB attributes. Public CVEs and simulated
cluster assessments have separate identities. The importer preserves previous
versions, including when a row disappears from a subsequent snapshot. Reimporting
the same rows keeps the same record IDs and adds no versions. Records marked
absent remain available through history. An absent row does not prove resolution.

PostgreSQL assigns a permanent UUID to every record, investigation and triage run.
Numeric keys remain internal to the store and older links still work. The UI shows
a short label. Its copy action returns the full UUID. Use the full value for API
lookups. Keep the sample and live routes separate.

For an existing installation, upgrade the stores from `backend/` without reimporting
the sample data. Run the second command only if the lab has already been initialized.

    uv run python -m app.storage.identifiers
    OPSPILOT_K8S_LAB=1 uv run python -m app.storage.identifiers

New imports and lab initialization include this step automatically.

## Triage history

**Investigations** opens on active cases. Use the status tabs, search and filters
to narrow the queue. Select a row to preview its next check, affected alerts,
supporting records and previous assessments. **Open investigation** shows the
milestones and a chronological history. Expand an event to inspect the exact
evidence, agent checks, analysis and sources or change decision. Expand an
earlier entry and choose **View this assessment and its evidence** to ask about
that finding. **Show latest assessment** returns to the most recent one.
**Back** returns to the selected case and filters.

Use the top bar to ask about the open investigation without typing an alert ID.

- “Run fresh triage” checks the active alert and its group again from the latest
  assessment. The investigation updates while the chat stays open.
- “What changed since the previous assessment?” compares the selected assessment
  with the one before it. “Compare the last two assessments” uses the newest pair.
- “Why did the supervisor request human review?” checks the saved decision and
  supporting evidence. Questions about history do not start another investigation.

In **Alerts**, filter to Dev and search for **ImagePullBackOff** on `aks-dev01`.
Select the alert name, then **History** to see source versions and the findings
that reference them. **Run investigation** in alert details requests fresh
triage of the alert and its group. In chat, try “Show triage history for
ALR-364742” or “Run fresh triage for ALR-364742”. Incidents and CVE assessments
also have a History view.

A sample alert joining one matching active group on the same cluster keeps the
investigation's identity. Earlier assessments retain the original evidence.
A shared incident or change alone cannot merge cases. In the live lab, distinct
pod and container occurrences stay separate. The investigation status tracks
OpsPilot's progress independently of the source alert status. **Needs review**
means evidence changed or the agent needs a decision. An alert can be resolved
while service recovery remains unconfirmed. **Recovery verified** requires
fresh rollout, readiness and HTTP evidence.

In the [live Kubernetes lab](lab/README.md), `k8s-monitoring-agent` publishes alerts
and `k8s-triage-agent` records the checks for each finding. Open a triage entry
and expand **Analysis and sources** to see the engine and any GPT planner used.
Unreviewed findings stay in operational history, separate from the RAG corpus.

The [combined fleet](lab/README.md#use-the-combined-fleet) shows the live lab
under Development on port 8000. The sample API keeps its own snapshot.
Requests to `/live/api` use the lab schema and a separate triage cache.
The exercise and repair each require their own one-time local confirmation.

Run the independent monitor in a second terminal from `backend/`.

    uv run python -m app.monitor --once    # one scan
    uv run python -m app.monitor           # repeat every 60 seconds

The worker checks active alerts and skips unchanged evidence. Acknowledging
an alert alone does not start another investigation. An already acknowledged
group gets a baseline on first observation. New symptoms, severity changes and
changes to relevant evidence trigger analysis. Explicit runs bypass reuse.
Dashboard alert counts, cluster status and automatic dashboard findings use
firing alerts. Acknowledged alerts remain in the **Active alerts** view.

**Agent activity** polls every 15 seconds. It shows the latest scan attempt, last
success, number of active alerts checked, new findings and the 20 most recent
saved runs. Zero new findings can mean the evidence is unchanged. A repeating
worker with no update for over 150 seconds shows **No recent signal**. Dashboard
coverage counts only firing alerts. Select the count outside findings to inspect them.

Dashboard responses are cached for up to 60 seconds per environment. A changed
import invalidates the cache. OpsPilot rejects findings when evidence changes
while a run is in progress. **Investigate** opens the selected finding and its evidence.
**Investigations → Run fleet investigation** starts fresh analysis across all environments and refreshes the dashboard.

### Reading the Overview

The health ring shows the percentage of the entire fleet confirmed healthy.
Critical and degraded clusters count as unhealthy. The live lab has limited
coverage and can be unknown. Select any health status or environment to open
the corresponding group on **Clusters**.

Investigation counts use one current stage per investigation in each store.
An in-progress batch is visible only while its PostgreSQL transaction is active.
Retired sample records stay in history. A missing live Pod still requires review.
**Agent ranking** sorts the queue by the score assigned by triage.
**Approvals** opens the original investigation for review.

**Outcomes** counts distinct investigations triaged in the last 24 hours and
independently verified recoveries. In a combined fleet these are live results only.
Time to triage measures detection to the first recorded finding. Recovery time
includes time waiting for a decision and ends with successful verification.
Missing timings are shown as unavailable. Sample timestamps never contribute
to live durations.

## Local API

| Request | Result |
| --- | --- |
| `GET /api/overview?env=all` | Read the dashboard snapshot, including CVE assessments. |
| `GET /api/vulnerabilities?env=dev` | Review CVE samples for the selected environment. |
| `POST /api/assistant` | Send `message`, `env`, optional `cluster_id`, `focus_id` and `focus_run_id`, and up to 10 messages in `history`. |
| `GET /api/activity` | Last monitor observations and recent saved runs. |
| `GET /api/operations` | Current investigation stages, scan status and change decisions. The combined dashboard reads live results from `/live/api/operations` separately. |
| `GET /api/investigations/{run_id}?env=dev` | Use a run UUID or legacy key to see the finding, linked records, assessments and decisions. |
| `GET /api/knowledge` | Reviewed passages, applicability and index coverage. |
| `GET /api/records?env=dev&kind=alert&source_id=ALR-364742` | Find the record UUID (`record_uid`). Optional filters include `cluster` and `include_removed`. |
| `GET /api/records/{record_id}/history?env=dev` | Use a record UUID or legacy key for versions, linked runs and decisions. |
| `POST /api/records/{record_id}/triage?env=dev` | Fresh triage for an active alert and its group. |
| `POST /api/triage/run?env=all` | Fresh dashboard triage across environments. |
